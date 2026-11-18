from datetime import datetime, timedelta
import json
import re
from json import dumps, loads
import secrets
import os
from pathlib import Path
from uuid import uuid4
from django.conf import settings
from django.http import HttpResponse
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from hospital.models import (UserProfile, Patient, DoctorAssignment, Appointment, PatientCareSession, Consultation, Medicine, Prescription, PrescriptionItem, PatientConsent, MedicalReport, HospitalOrganization, PatientRecordChunk, PatientCondition, PatientAllergy, LabResult)
from hospital.fields import _cipher
from hospital.serializers import PatientRegistrationSerializer, AppointmentInputSerializer, AppointmentUpdateInputSerializer, ConsultationInputSerializer, PrescriptionInputSerializer
from hospital.api.common import json_response, get_request_user, parse_body, patient_accessible_by_doctor, patient_assigned_or_consented_for_doctor, patient_has_active_doctor_session, record_audit, patient_payload, receptionist_hospital, assignment_payload, appointment_payload
from .rag import parse_document, section_chunks, embed_texts, hybrid_rank, generate_grounded_answer, generate_clinical_summary, generate_brief_summary, concise_sentence


def _rag_patient(patient_key):
    return Patient.objects.filter(Q(patient_id=str(patient_key)) | Q(id=patient_key if str(patient_key).isdigit() else 0)).first()


def patient_by_identifier(patient_key):
    """Resolve the public patient code used by the portals or an internal PK."""
    value = str(patient_key or '').strip()
    if not value:
        return None
    query = Q(patient_id=value)
    if value.isdigit():
        query |= Q(pk=int(value))
    return Patient.objects.filter(query).first()


def resolve_prescription_medicine(request, patient, item):
    """Link the catalog selection in the doctor portal to its inventory row."""
    medicine_id = item.get('medicine_id')
    if medicine_id:
        return Medicine.objects.filter(pk=medicine_id).first()
    name = str(item.get('medicine_name') or '').strip()
    if not name:
        return None
    return Medicine.objects.filter(name__iexact=name).order_by('id').first()


def doctor_patient_directory_payload(patient):
    """Return the doctor directory representation after access filtering."""
    return patient_payload(patient, None)


def _rag_authorized(request, patient):
    actor = get_request_user(request)
    return bool(actor and actor.role == 'doctor' and patient_accessible_by_doctor(patient, actor))


def _store_private_report(upload):
    upload.seek(0)
    raw = upload.read()
    upload.seek(0)
    storage_key = f'{uuid4().hex}.enc'
    root = Path(os.environ.get('MEDISYNC_PRIVATE_DOCUMENTS_DIR', str(settings.BASE_DIR / 'private_medical_records')))
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    target = root / storage_key
    target.write_bytes(_cipher().encrypt(raw))
    os.chmod(target, 0o600)
    return storage_key


def _prescription_item_dates(duration):
    """Calculate an end date for unambiguous day/week durations only."""
    start = timezone.localdate()
    match = re.fullmatch(r'\s*(\d+)\s*(days?|weeks?)\s*', str(duration or ''), re.I)
    if not match:
        return start, None
    amount = int(match.group(1))
    days = amount * (7 if match.group(2).lower().startswith('week') else 1)
    return start, start + timedelta(days=max(days - 1, 0))


def _patient_clinical_context(patient):
    today = timezone.localdate()
    conditions = [{
        'name': item.name, 'status': item.status, 'recorded_at': item.recorded_at.isoformat(),
        'source_reference': f'condition:{item.id}', 'source_ref': item.source_ref,
        'is_synthetic': patient.is_synthetic,
    } for item in patient.documented_conditions.order_by('-recorded_at')]
    allergies = [{
        'substance': item.substance, 'reaction': item.reaction or 'Not recorded',
        'severity': item.severity, 'status': item.status, 'recorded_at': item.recorded_at.isoformat(),
        'source_reference': f'allergy:{item.id}', 'source_ref': item.source_ref,
        'is_synthetic': patient.is_synthetic,
    } for item in patient.documented_allergies.order_by('-recorded_at')]
    labs = [{
        'analyte': item.analyte, 'value': item.value, 'unit': item.unit,
        'reference_range': item.reference_range, 'flag': item.flag,
        'measured_at': item.measured_at.isoformat(),
        'source_reference': f'lab:{item.id}', 'source_ref': item.source_ref,
        'is_synthetic': patient.is_synthetic,
    } for item in patient.lab_results.order_by('-measured_at')]
    active_items = PrescriptionItem.objects.filter(
        prescription__patient=patient,
        prescription__status__in=['Pending', 'Dispensed', 'Partially Dispensed'],
        lifecycle_status='Active',
    ).filter(Q(start_date__isnull=True) | Q(start_date__lte=today)).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    ).select_related('prescription', 'medicine', 'prescription__doctor').order_by('-prescription__created_at')
    medications = [{
        'name': item.medicine.name, 'dosage': item.dosage, 'frequency': item.frequency,
        'duration': item.duration, 'start_date': item.start_date.isoformat() if item.start_date else None,
        'end_date': item.end_date.isoformat() if item.end_date else None,
        'prescription_status': item.prescription.status,
        'lifecycle_status': item.lifecycle_status,
        'prescription_number': item.prescription.prescription_number,
        'source_reference': f'medication:{item.id}',
        'prescription_reference': f'prescription:{item.prescription.prescription_number}',
        'is_synthetic': patient.is_synthetic,
    } for item in active_items]
    return {
        'conditions': conditions,
        'allergies': allergies,
        'lab_results': labs,
        'active_medications': medications,
        'allergy_information_recorded': bool(allergies) or bool(patient.allergies.strip()),
    }


def _create_prescription_item(prescription, medicine, item):
    start_date, end_date = _prescription_item_dates(item.get('duration', '7 days'))
    return PrescriptionItem.objects.create(
        prescription=prescription,
        medicine=medicine,
        dosage=item.get('dosage', '1 tablet'),
        frequency=item.get('frequency', 'Once daily'),
        duration=item.get('duration', '7 days'),
        quantity_prescribed=item.get('quantity_prescribed', item.get('quantity', 10)),
        instructions=item.get('instructions', ''),
        lifecycle_status='Active',
        start_date=start_date,
        end_date=end_date,
    )


def _index_legacy_consultations(patient):
    """Bring existing encrypted consultation notes into the patient-only index."""
    existing = set(PatientRecordChunk.objects.filter(patient=patient,source_ref__startswith='consultation:').values_list('source_ref',flat=True))
    consultations = list(patient.consultations.select_related('doctor').order_by('consultation_date'))
    pending=[]
    for item in consultations:
        ref=f'consultation:{item.id}'
        if ref in existing: continue
        payload={'Chief Complaint':item.symptoms,'Assessment':item.diagnosis,'Treatment':item.treatment,'Clinical Notes':item.notes,'Vitals':item.vitals}
        parts=section_chunks(json.dumps(payload,ensure_ascii=False,default=str))
        for part in parts: pending.append((item,ref,part))
    if not pending: return
    vectors=embed_texts([row[2] for row in pending])
    if len(vectors)!=len(pending): raise RuntimeError('Embedding provider returned an incomplete result.')
    PatientRecordChunk.objects.bulk_create([PatientRecordChunk(patient=patient,patient_id_tag=patient.patient_id,record_date=item.consultation_date.date(),document_type='Consultation',department=item.doctor.department or item.doctor.specialization,attending_physician=item.doctor.title,source_name=f'Consultation {item.id}',source_ref=ref,chunk_index=index,content=content,embedding=dumps(vector),created_by=item.doctor) for index,((item,ref,content),vector) in enumerate(zip(pending,vectors))])


def patient_record_ingest(request):
    actor = get_request_user(request)
    data = request.data if hasattr(request, 'data') else parse_body(request)
    patient = _rag_patient(data.get('patient_id'))
    if not patient: return json_response({'error':'Patient not found.'}, status=404)
    if not _rag_authorized(request, patient): return json_response({'error':'You do not have assigned or consented access to this patient.'}, status=403)
    upload = request.FILES.get('file')
    try:
        text = parse_document(upload) if upload else str(data.get('text',''))[:200000]
        if not text.strip(): raise ValueError('The uploaded record contains no extractable text.')
        pieces = section_chunks(text)
        if not pieces: raise ValueError('No clinical sections could be extracted.')
        record_date = datetime.strptime(str(data.get('record_date','')),'%Y-%m-%d').date()
        document_type = str(data.get('document_type','')).strip()[:80]
        if not document_type: raise ValueError('document_type is required.')
        vectors = embed_texts(pieces)
        if len(vectors) != len(pieces): raise RuntimeError('Embedding provider returned an incomplete result.')
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return json_response({'error':str(exc)},status=400)
    except RuntimeError as exc:
        return json_response({'error':str(exc)},status=503)
    source_name = upload.name[:255] if upload else str(data.get('source_name','Clinical note'))[:255]
    report = None
    if upload:
        try:
            storage_key = _store_private_report(upload)
            report = MedicalReport.objects.create(
                patient=patient, uploaded_by=actor, title=source_name,
                report_type=document_type, storage_key=storage_key,
                recorded_at=timezone.make_aware(datetime.combine(record_date, datetime.min.time())),
            )
        except Exception as exc:
            return json_response({'error': f'Could not securely store the source document: {exc}'}, status=500)
    rows=[]
    for index,(content,vector) in enumerate(zip(pieces,vectors)):
        rows.append(PatientRecordChunk(patient=patient,patient_id_tag=patient.patient_id,record_date=record_date,document_type=document_type,department=actor.department or '',attending_physician=actor.title,source_name=source_name,source_ref=str(data.get('source_ref',''))[:100],chunk_index=index,content=content,embedding=dumps(vector),created_by=actor))
    PatientRecordChunk.objects.bulk_create(rows)
    record_audit(request,'INGEST_PATIENT_RECORD','PatientRecordChunk',f'{patient.patient_id}:{len(rows)}',patient)
    record_audit(request,'INGEST_PATIENT_RECORD', 'MedicalReport' if report else 'PatientRecordChunk', report.id if report else f'{patient.patient_id}:{len(rows)}', patient)
    return json_response({'patient_id':patient.patient_id,'document_type':document_type,'chunks_ingested':len(rows),'source_name':source_name,'report_id':report.id if report else None},status=201)


def patient_rag_query(request):
    actor = get_request_user(request)
    data = request.data if hasattr(request, 'data') else parse_body(request)
    patient = _rag_patient(data.get('patient_id'))
    question = str(data.get('query','')).strip()
    if not patient: return json_response({'error':'Patient not found.'},status=404)
    if not _rag_authorized(request,patient): return json_response({'error':'You do not have assigned or consented access to this patient.'},status=403)
    if not question or len(question)>2000: return json_response({'error':'query is required and must be under 2000 characters.'},status=400)
    try:
        _index_legacy_consultations(patient)
    except RuntimeError as exc:
        return json_response({'error':str(exc)},status=503)
    chunks=list(PatientRecordChunk.objects.filter(patient=patient,patient_id_tag=patient.patient_id).exclude(embedding='').order_by('-record_date')[:500])
    if not chunks:
        record_audit(request,'QUERY_PATIENT_RAG','PatientRecordChunk','no-sources',patient)
        return json_response({'patient_id':patient.patient_id,'answer':'The requested information is not available in the provided patient records.','sources':[]},status=200)
    try:
        vectors=embed_texts([question])
        if not vectors or not vectors[0]:
            raise RuntimeError('The local embedding service returned no query vector.')
        query_vector=vectors[0]
        for chunk in chunks: chunk.embedding=loads(chunk.embedding)
        sources=hybrid_rank(question,query_vector,chunks)
        answer=generate_grounded_answer(question,sources)
    except RuntimeError as exc:
        return json_response({'error':str(exc)},status=503)
    citations=[]
    for idx,chunk in enumerate(sources,1):
        citations.append({'id':f'S{idx}','record_date':chunk.record_date.isoformat(),'document_type':chunk.document_type,'department':chunk.department,'attending_physician':chunk.attending_physician,'source_name':chunk.source_name,'excerpt':chunk.content})
    record_audit(request,'QUERY_PATIENT_RAG','PatientRecordChunk',patient.patient_id,patient)
    return json_response({'patient_id':patient.patient_id,'answer':answer,'sources':citations},status=200)


def patient_record_summary(request):
    """Return a structured, cited patient summary for an authorized doctor."""
    data = request.data if hasattr(request, 'data') else parse_body(request)
    patient = _rag_patient(data.get('patient_id'))
    if not patient: return json_response({'error':'Patient not found.'},status=404)
    if not _rag_authorized(request,patient): return json_response({'error':'You do not have assigned or consented access to this patient.'},status=403)
    try:
        _index_legacy_consultations(patient)
    except RuntimeError as exc:
        return json_response({'error':str(exc)},status=503)
    chunks=list(PatientRecordChunk.objects.filter(patient=patient,patient_id_tag=patient.patient_id).exclude(embedding='').order_by('-record_date')[:500])
    query='Summarize the patient history, including documented diagnoses, symptoms, treatments, medications, and follow-up. Include only information supported by the records.'
    context = _patient_clinical_context(patient)
    references = []
    def add_reference(source_id, record_date, record_type, source_name, excerpt, download_url=''):
        reference = {
            'id': str(source_id), 'record_date': str(record_date or ''),
            'document_type': record_type, 'source_name': source_name,
            'excerpt': str(excerpt), 'is_synthetic': patient.is_synthetic,
        }
        if download_url:
            reference['download_url'] = download_url
        references.append(reference)

    for key, label, title_key in (
        ('conditions', 'Medical condition', 'name'),
        ('allergies', 'Allergy', 'substance'),
        ('lab_results', 'Laboratory result', 'analyte'),
        ('active_medications', 'Active medication', 'name'),
    ):
        for item in context[key]:
            add_reference(item['source_reference'], item.get('recorded_at') or item.get('measured_at') or item.get('start_date'), label, item.get(title_key, label), json.dumps(item, ensure_ascii=False))

    consultations = list(patient.consultations.select_related('doctor').order_by('-consultation_date')[:30])
    consultation_records = []
    for item in consultations:
        source_id = f'consultation:{item.id}'
        row = {
            'source_reference': source_id,
            'record_date': item.consultation_date.date().isoformat(),
            'diagnosis': item.diagnosis, 'symptoms': item.symptoms,
            'treatment': item.treatment, 'notes': item.notes, 'vitals': item.vitals,
            'doctor': item.doctor.title, 'is_synthetic': patient.is_synthetic,
        }
        consultation_records.append(row)
        add_reference(source_id, row['record_date'], 'Consultation', f'Consultation {item.id}', json.dumps(row, ensure_ascii=False, default=str))

    report_records = []
    for report in patient.reports.order_by('-recorded_at')[:30]:
        source_id = f'report:{report.id}'
        row = {
            'source_reference': source_id,
            'record_date': report.recorded_at.date().isoformat(),
            'title': report.title, 'report_type': report.report_type,
            'uploaded_by': report.uploaded_by.title, 'is_synthetic': patient.is_synthetic,
        }
        report_records.append(row)
        add_reference(source_id, row['record_date'], 'Medical report', report.title, json.dumps(row, ensure_ascii=False), f'/doctor/reports/{report.id}/document/')

    if patient.condition and not context['conditions']:
        source_id = f'patient:{patient.patient_id}'
        row = {'condition': patient.condition, 'updated_at': patient.updated_at.isoformat(), 'is_synthetic': patient.is_synthetic}
        add_reference(source_id, patient.updated_at.date().isoformat(), 'Patient profile', 'Current condition field', json.dumps(row, ensure_ascii=False))
    if patient.allergies and not context['allergies']:
        source_id = f'patient-allergies:{patient.patient_id}'
        row = {'allergy_information': patient.allergies, 'updated_at': patient.updated_at.isoformat(), 'is_synthetic': patient.is_synthetic}
        add_reference(source_id, patient.updated_at.date().isoformat(), 'Patient profile', 'Legacy allergy field', json.dumps(row, ensure_ascii=False))

    records = {
        'is_synthetic': patient.is_synthetic,
        'conditions': context['conditions'],
        'active_medications': context['active_medications'],
        'allergies': context['allergies'],
        'allergy_information_recorded': context['allergy_information_recorded'],
        'laboratory_results': context['lab_results'],
        'previous_consultations': consultation_records,
        'medical_reports': report_records,
        'current_condition_text': patient.condition if not context['conditions'] else '',
        'legacy_allergy_text': patient.allergies if not context['allergies'] else '',
    }
    try:
        sources=[]
        if chunks:
            vectors=embed_texts([query])
            if not vectors: raise RuntimeError('Embedding provider returned an incomplete result.')
            query_vector=vectors[0]
            for chunk in chunks: chunk.embedding=loads(chunk.embedding)
            sources=hybrid_rank(query,query_vector,chunks)
        for idx, chunk in enumerate(sources, 1):
            source_id=f'S{idx}'
            add_reference(source_id, chunk.record_date.isoformat(), chunk.document_type, chunk.source_name or f'Record chunk {chunk.id}', chunk.content)
        summary=generate_clinical_summary(patient.patient_id, records, references)
    except RuntimeError as exc:
        return json_response({'error':str(exc)},status=503)

    # Keep retrieved past reports visible if the model returns valid JSON but
    # omits historical findings. This is a cited extractive fallback, not a
    # model-generated clinical claim.
    if not summary['relevant_medical_history']:
        summary['relevant_medical_history'] = [
            {
                'text': f"{chunk.document_type} record excerpt: {chunk.content[:600]}",
                'source_references': [f'S{idx}'],
            }
            for idx, chunk in enumerate(sources, 1)
        ]

    # These fields are sourced directly from authorized database records so a
    # generation error cannot invent the current conditions, medications, or labs.
    summary['is_synthetic'] = patient.is_synthetic
    summary['active_conditions']=[{'text':f"{row['name']} ({row['status']})",'source_references':[row['source_reference']]} for row in context['conditions'] if row['status']=='Active']
    summary['active_medications']=[{'text':f"{row['name']} {row['dosage']} · {row['frequency']} · since {row['start_date'] or 'date not recorded'} · {row['lifecycle_status']}",'source_references':[row['source_reference']]} for row in context['active_medications']]
    summary['allergies']=[{'text':f"{row['substance']} — reaction: {row['reaction']}; severity: {row['severity']}",'source_references':[row['source_reference']]} for row in context['allergies'] if row['status']=='Active']
    if not summary['allergies'] and patient.allergies:
        summary['allergies']=[{'text':patient.allergies,'source_references':[f'patient-allergies:{patient.patient_id}']}]
    summary['previous_diagnoses']=[{'text':row['diagnosis'],'source_references':[row['source_reference']]} for row in consultation_records if row['diagnosis']]
    summary['important_lab_findings']=[
        {'text':f"{row['analyte']}: {row['value']} {row['unit']} ({row['flag']}; reference {row['reference_range']}) on {row['measured_at'][:10]}",'source_references':[row['source_reference']]}
        for row in context['lab_results'] if row['flag'] not in ('Normal', 'Unknown')
    ][:12]
    summary['items_for_doctor_review']=[
        {'text':f"Review {row['analyte']} result {row['value']} {row['unit']} ({row['flag']}; reference {row['reference_range']}) recorded {row['measured_at'][:10]}.",
         'source_references':[row['source_reference']]}
        for row in context['lab_results'] if row['flag'] not in ('Normal', 'Unknown')
    ][:12]
    lab_values = {}
    for row in context['lab_results']:
        lab_values.setdefault(row['analyte'].casefold(), {}).setdefault(row['measured_at'], set()).add(row['value'])
    summary['conflicting_records']=[
        {'text':f"Conflicting {analyte} values were recorded on {measured_at[:10]}: {', '.join(sorted(values))}.",
         'source_references':[row['source_reference'] for row in context['lab_results'] if row['analyte'].casefold()==analyte and row['measured_at']==measured_at]}
        for analyte, dated in lab_values.items()
        for measured_at, values in dated.items() if len(values)>1
    ]
    missing=list(summary['missing_information'])
    if not context['allergy_information_recorded']:
        missing.append('No allergy information recorded.')
    if not consultation_records and not context['lab_results'] and not report_records and not sources:
        missing.append('No previous consultations, laboratory results, or reports are recorded.')
    summary['missing_information']=list(dict.fromkeys(missing))
    if not summary['brief_summary']['text']:
        fallback_rows = []
        for field in (
            'important_clinical_highlights', 'historical_changes',
            'relevant_medical_history', 'important_lab_findings',
            'previous_diagnoses', 'active_conditions',
        ):
            fallback_rows = [
                row for row in summary[field]
                if 'record excerpt:' not in row['text'].casefold()
            ]
            if fallback_rows:
                break
        if fallback_rows:
            selected = fallback_rows[:2]
            try:
                ai_brief = generate_brief_summary(selected, references)
            except RuntimeError:
                ai_brief = {'text': '', 'source_references': []}
            if ai_brief['text']:
                summary['brief_summary'] = ai_brief
            else:
                summary['brief_summary'] = {
                    'text': concise_sentence('; '.join(row['text'].rstrip('. ') for row in selected)),
                    'source_references': list(dict.fromkeys(
                        ref for row in selected for ref in row['source_references']
                    )),
                }
    citations=references
    record_audit(request,'SUMMARIZE_PATIENT_RECORD','PatientRecordChunk',patient.patient_id,patient)
    return json_response({'patient_id':patient.patient_id,'summary':summary,'sources':citations},status=200)


def reception_overview(request):
    hospital = receptionist_hospital(get_request_user(request))
    if not hospital:
        return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
    today = timezone.localdate()
    appointments = Appointment.objects.filter(patient__hospital=hospital)
    patients = Patient.objects.filter(hospital=hospital)
    return json_response({
        'total_patients': patients.count(),
        'scheduled_today': appointments.filter(date=today).count(),
        'upcoming_appointments': appointments.filter(date__gt=today, status__in=['Requested', 'Scheduled', 'Confirmed']).count(),
        'completed': appointments.filter(status='Completed').count(),
        'cancelled': appointments.filter(status='Cancelled').count(),
        'checked_in': appointments.filter(date=today, status='In Progress').count(),
        'recent_patients': [patient_payload(p, get_request_user(request)) for p in patients.order_by('-created_at')[:5]],
    })


@csrf_exempt
@transaction.atomic
def patients_list_create(request):
    if request.method == 'GET':
        q = request.GET.get('q', '').strip()
        doctor_id = request.GET.get('doctor_id')

        qs = Patient.objects.all().select_related('assigned_doctor')
        req_user = get_request_user(request)
        if req_user and req_user.role == 'receptionist':
            hospital = receptionist_hospital(req_user)
            if not hospital:
                return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
            qs = qs.filter(hospital=hospital)
        if req_user and req_user.role == 'doctor':
            qs = qs.filter(
                Q(assigned_doctor=req_user)
                | (Q(consents__granted_to=req_user, consents__revoked_at__isnull=True)
                   & (Q(consents__expires_at__isnull=True) | Q(consents__expires_at__gt=timezone.now())))
            ).distinct()
        elif req_user and req_user.role == 'patient':
            qs = qs.filter(user=req_user.user)
        if q:
            qs = qs.filter(
                Q(name__icontains=q) |
                Q(patient_id__icontains=q) |
                Q(phone__icontains=q)
            )
        if doctor_id:
            qs = qs.filter(assigned_doctor_id=doctor_id)

        qs = qs.order_by('-created_at')
        if req_user and req_user.role == 'doctor':
            return json_response([doctor_patient_directory_payload(patient) for patient in qs])
        return json_response([patient_payload(p, req_user) for p in qs])

    elif request.method == 'POST':
        req_user = get_request_user(request)
        if not req_user or req_user.role != 'receptionist':
            return json_response({'error': 'Permission denied: Only receptionists can register patients'}, status=403)
        hospital = receptionist_hospital(req_user)
        if not hospital:
            return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)

        serializer = PatientRegistrationSerializer(data=parse_body(request))
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        data = serializer.validated_data
        if req_user.role == 'receptionist':
            # Registration staff collect demographics and contact data only.
            for field in ('condition', 'blood_group', 'emergency_contact', 'allergies'):
                data[field] = ''
        name = data['name'].strip()

        contact_match = Q()
        has_contact = False
        if data.get('phone'):
            contact_match |= Q(phone__iexact=data['phone'].strip())
            has_contact = True
        if data.get('email'):
            contact_match |= Q(email__iexact=data['email'].strip())
            has_contact = True
        duplicates = Patient.objects.filter(hospital=hospital, name__iexact=name)
        if has_contact:
            duplicates = duplicates.filter(contact_match)
        else:
            duplicates = duplicates.filter(age=data.get('age'), gender=data.get('gender'))
        existing = duplicates.first()
        if existing:
            return json_response({'error': f"A matching patient already exists ({existing.patient_id}). Search the patient directory and use that record."}, status=409)

        # Generate unique patient ID: PT-XXXX
        last_patient = Patient.objects.order_by('-id').first()
        next_num = 2082 if not last_patient else (2080 + last_patient.id + 1)
        patient_id = f"PT-{next_num}"
        while Patient.objects.filter(patient_id=patient_id).exists():
            next_num += 1
            patient_id = f"PT-{next_num}"

        doctor = None
        doc_id = data.get('doctor_id') or data.get('assigned_doctor_id')
        if doc_id:
            doctor = hospital.doctors.filter(id=doc_id, role='doctor').first()
            if not doctor:
                return json_response({'error': 'Choose a doctor registered with your hospital.'}, status=400)

        tones = ['rose', 'peach', 'lavender', 'blue', 'green', 'yellow']
        tone = data.get('tone') or tones[next_num % len(tones)]

        patient = Patient.objects.create(
            patient_id=patient_id,
            hospital=hospital,
            name=name,
            tone=tone,
            age=int(data.get('age', 30)),
            gender=data.get('gender', 'Other'),
            phone=data.get('phone', ''),
            email=data.get('email', ''),
            address=data.get('address', ''),
            condition=data.get('condition', 'General checkup'),
            blood_group=data.get('blood_group', ''),
            emergency_contact=data.get('emergency_contact', ''),
            allergies=data.get('allergies', ''),
            assigned_doctor=doctor,
            assigned_at=timezone.now() if doctor else None,
        )

        if doctor:
            DoctorAssignment.objects.create(
                patient=patient,
                doctor=doctor,
                assigned_by=req_user if req_user else None,
                status='Active',
                notes='Initial assignment on registration'
            )

        return json_response(patient.to_dict(), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


@csrf_exempt
def patient_detail(request, patient_id):
    patient = patient_by_identifier(patient_id)
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)

    req_user = get_request_user(request)
    if req_user and req_user.role == 'receptionist':
        hospital = receptionist_hospital(req_user)
        if not hospital or patient.hospital_id != hospital.id:
            return json_response({'error': 'Patient record not found.'}, status=404)

    if request.method == 'GET':
        if req_user and req_user.role == 'doctor' and not patient_accessible_by_doctor(patient, req_user):
            return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
        if req_user and req_user.role == 'doctor' and not patient_has_active_doctor_session(patient, req_user):
            return json_response({'error': 'Start a patient session before viewing clinical details.'}, status=409)
        if req_user and req_user.role == 'patient' and patient.user_id != req_user.user_id:
            return json_response({'error': 'Patient record not found.'}, status=404)
        if req_user and req_user.role in ['doctor', 'patient']:
            record_audit(request, 'READ_PATIENT_RECORD', 'Patient', patient.patient_id, patient)
        data = patient_payload(patient, req_user)
        data['assignment_history'] = [assignment_payload(a, req_user) for a in patient.assignment_history.order_by('-assigned_at')]
        return json_response(data)

    elif request.method in ['PUT', 'PATCH']:
        if not req_user or req_user.role not in ['receptionist', 'doctor', 'patient']:
            return json_response({'error': 'Permission denied: Cannot modify patient information'}, status=403)
        if req_user.role == 'doctor' and not patient_accessible_by_doctor(patient, req_user):
            return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
        if req_user.role == 'doctor' and not patient_has_active_doctor_session(patient, req_user):
            return json_response({'error': 'Start a patient session before changing clinical details.'}, status=409)
        if req_user.role == 'patient' and patient.user_id != req_user.user_id:
            return json_response({'error': 'Patient record not found.'}, status=404)

        data = parse_body(request)
        serializer = PatientRegistrationSerializer(data=data, partial=True)
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        if req_user.role == 'patient' or req_user.role == 'receptionist':
            editable = ['name', 'age', 'gender', 'phone', 'email', 'address']
        else:
            editable = ['name', 'age', 'gender', 'phone', 'email', 'address', 'condition', 'blood_group', 'emergency_contact', 'allergies']
        for field, value in serializer.validated_data.items():
            if field in editable:
                setattr(patient, field, value)
        patient.save()
        record_audit(request, 'UPDATE_PATIENT_RECORD', 'Patient', patient.patient_id, patient)
        return json_response(patient_payload(patient, req_user))

    return HttpResponseNotAllowed(['GET', 'PUT', 'PATCH'])


@csrf_exempt
@transaction.atomic
def patient_assign_doctor(request, patient_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user = get_request_user(request)
    if not req_user or req_user.role != 'receptionist':
        return json_response({'error': 'Permission denied: Only receptionists can assign doctors'}, status=403)
    hospital = receptionist_hospital(req_user)
    if not hospital:
        return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)

    patient = patient_by_identifier(patient_id)
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)
    if patient.hospital_id != hospital.id:
        return json_response({'error': 'Patient record not found.'}, status=404)

    data = parse_body(request)
    doctor_id = data.get('doctor_id')
    notes = data.get('notes', 'Assigned from Reception Portal')

    if not doctor_id:
        return json_response({'error': 'Doctor ID is required for assignment'}, status=400)

    doctor = hospital.doctors.filter(id=doctor_id, role='doctor').first()
    if not doctor:
        return json_response({'error': 'Selected doctor not found or is not registered as a doctor'}, status=404)

    if patient.care_sessions.filter(ended_at__isnull=True).exists() or patient.appointments.filter(status='In Progress').exists():
        return json_response({'error': 'End the active patient session or appointment before changing the doctor assignment.'}, status=409)

    patient.appointments.exclude(doctor=doctor).filter(status__in=['Requested', 'Scheduled']).update(status='Cancelled')
    patient.assignment_history.filter(status__in=['Active', 'Pending']).update(status='Reassigned')
    patient.assigned_doctor = None
    patient.assigned_at = None
    patient.save(update_fields=['assigned_doctor', 'assigned_at', 'updated_at'])

    assignment = patient.assignment_history.filter(doctor=doctor, status='Pending').order_by('-assigned_at').first()
    appointment = patient.appointments.filter(doctor=doctor, status__in=['Requested', 'Scheduled']).order_by('-created_at').first()
    if assignment is None:
        assignment = DoctorAssignment.objects.create(
            patient=patient, doctor=doctor, assigned_by=req_user,
            status='Pending', notes=notes,
        )
    if appointment is None:
        now = timezone.localtime()
        appointment = Appointment.objects.create(
            patient=patient, doctor=doctor, date=timezone.localdate(),
            time=now.strftime('%I:%M %p'), visit_type='Consultation',
            detail=f'New patient assignment request · {doctor.specialization}',
            status='Requested', notes=notes,
        )
    elif appointment.status != 'Requested':
        appointment.status = 'Requested'
        appointment.detail = f'New patient assignment request · {doctor.specialization}'
        appointment.notes = notes
        appointment.save(update_fields=['status', 'detail', 'notes', 'updated_at'])

    return json_response({
        'message': f"Sent {patient.name} to {doctor.title} for appointment acceptance.",
        'patient': patient_payload(patient, req_user),
        'assignment': assignment_payload(assignment, req_user),
        'appointment': appointment_payload(appointment, req_user),
    })


@csrf_exempt
def appointments_list_create(request):
    if request.method == 'GET':
        q = request.GET.get('q', '').strip()
        doctor_id = request.GET.get('doctor_id')
        patient_id = request.GET.get('patient_id')
        date_str = request.GET.get('date')

        qs = Appointment.objects.all().select_related('patient', 'doctor')
        req_user = get_request_user(request)
        if req_user and req_user.role == 'doctor':
            qs = qs.filter(doctor=req_user).filter(
                Q(patient__assigned_doctor=req_user)
                | (Q(patient__consents__granted_to=req_user, patient__consents__revoked_at__isnull=True)
                   & (Q(patient__consents__expires_at__isnull=True)
                      | Q(patient__consents__expires_at__gt=timezone.now())))
                | Q(patient__assignment_history__doctor=req_user, patient__assignment_history__status='Pending')
                | Q(patient__assigned_doctor__isnull=True, status__in=['Requested', 'Scheduled'])
            ).distinct()
            qs = qs.exclude(status__in=['Cancelled', 'No Show'])
        elif req_user and req_user.role == 'receptionist':
            hospital = receptionist_hospital(req_user)
            if not hospital:
                return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
            qs = qs.filter(patient__hospital=hospital)
        if q:
            qs = qs.filter(
                Q(patient__name__icontains=q) |
                Q(detail__icontains=q) |
                Q(doctor__title__icontains=q)
            )
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)
        if patient_id:
            qs = qs.filter(patient__patient_id=patient_id)
        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                qs = qs.filter(date=target_date)
            except ValueError:
                pass

        qs = qs.order_by('-date', 'time')
        return json_response([appointment_payload(a, req_user) for a in qs])

    elif request.method == 'POST':
        serializer = AppointmentInputSerializer(data=parse_body(request))
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        data = serializer.validated_data
        req_user = get_request_user(request)
        if not req_user or req_user.role not in ['doctor', 'receptionist']:
            return json_response({'error': 'Permission denied.'}, status=403)
        patient_id_val = data['patient_id']
        time_val = data['time'].strftime('%I:%M %p')
        hospital = receptionist_hospital(req_user) if req_user.role == 'receptionist' else None
        if req_user.role == 'receptionist' and not hospital:
            return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
        patients_qs = Patient.objects.all()
        if hospital:
            patients_qs = patients_qs.filter(hospital=hospital)
        patient = patients_qs.filter(patient_id=patient_id_val).first()
        if not patient:
            return json_response({'error': 'Patient not found in this hospital. Search or register the patient first.'}, status=404)

        # Doctor
        doctor = None
        doc_id = data.get('doctor_id')
        if req_user.role == 'doctor':
            doctor = req_user
            if not patient_accessible_by_doctor(patient, doctor):
                return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
        else:
            doctor = hospital.doctors.filter(id=doc_id, role='doctor', is_available=True).first() if doc_id else None
            if not doctor:
                return json_response({'error': 'Select an available doctor registered with this hospital.'}, status=400)

        reason = data.get('reason', 'Consultation').strip()
        detail = data.get('detail') or f"{reason} · {doctor.specialization}"

        appointment = Appointment.objects.create(
            patient=patient,
            doctor=doctor,
            date=data['date'],
            time=time_val,
            visit_type=reason,
            detail=detail,
            status='Scheduled',
            priority=data.get('priority', 'Normal'),
            notes=data.get('notes', ''),
        )
        record_audit(request, 'BOOK_APPOINTMENT', 'Appointment', appointment.appointment_code, patient)
        return json_response(appointment_payload(appointment, req_user), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


@csrf_exempt
@transaction.atomic
def appointment_update_status(request, appt_id):
    if request.method not in ['PATCH', 'PUT']:
        return HttpResponseNotAllowed(['PATCH', 'PUT'])

    appointment = Appointment.objects.filter(id=appt_id).first()
    if not appointment:
        return json_response({'error': 'Appointment not found'}, status=404)

    req_user = get_request_user(request)
    serializer = AppointmentUpdateInputSerializer(data=parse_body(request), partial=True)
    if not serializer.is_valid() or not serializer.validated_data:
        return json_response({'error': serializer.errors or 'Provide appointment changes.'}, status=400)
    changes = serializer.validated_data
    if req_user.role == 'doctor':
        if appointment.doctor_id != req_user.id:
            return json_response({'error': 'You cannot update another doctor’s appointment.'}, status=403)
        if set(changes) != {'status'}:
            return json_response({'error': 'Doctors may only accept or start an appointment. Complete it by saving the consultation workspace.'}, status=400)
        if changes['status'] == 'Confirmed':
            if appointment.status not in ('Requested', 'Scheduled'):
                return json_response({'error': 'Only requested appointments can be accepted.'}, status=409)
            if appointment.patient.assigned_doctor_id not in (None, req_user.id):
                return json_response({'error': 'Reception must route this patient to you before you can accept.'}, status=403)
            pending_assignment = appointment.patient.assignment_history.filter(doctor=req_user, status='Pending').first()
            if appointment.status == 'Requested' and not pending_assignment and appointment.patient.assigned_doctor_id is not None:
                return json_response({'error': 'This appointment has no pending receptionist assignment.'}, status=409)
            appointment.patient.assignment_history.filter(status='Active').exclude(doctor=req_user).update(status='Reassigned')
            if pending_assignment:
                pending_assignment.status = 'Active'
                pending_assignment.save(update_fields=['status'])
            elif appointment.patient.assigned_doctor_id is None:
                DoctorAssignment.objects.create(
                    patient=appointment.patient, doctor=req_user, status='Active',
                    notes='Accepted receptionist appointment request',
                )
            if appointment.patient.assigned_doctor_id is None:
                appointment.patient.assigned_doctor = req_user
                appointment.patient.assigned_at = timezone.now()
                appointment.patient.save(update_fields=['assigned_doctor', 'assigned_at', 'updated_at'])
            appointment.patient.appointments.filter(
                doctor=req_user, status='Requested',
            ).exclude(pk=appointment.pk).update(status='Cancelled')
            appointment.status = 'Confirmed'
            appointment.save(update_fields=['status', 'updated_at'])
            record_audit(request, 'ACCEPT_APPOINTMENT', 'Appointment', appointment.appointment_code, appointment.patient)
            return json_response(appointment_payload(appointment, req_user))
        if changes['status'] != 'In Progress':
            return json_response({'error': 'Doctors may only accept a request or start a confirmed appointment.'}, status=400)
        if not patient_assigned_or_consented_for_doctor(appointment.patient, req_user):
            return json_response({'error': 'Reception must assign this patient to you, or the patient must grant consent, before care can start.'}, status=403)
        if appointment.status != 'Confirmed':
            return json_response({'error': 'This appointment cannot be started in its current status.'}, status=409)
        appointment.status = 'In Progress'
        appointment.started_at = timezone.now()
    elif req_user.role == 'receptionist':
        hospital = receptionist_hospital(req_user)
        if not hospital or appointment.patient.hospital_id != hospital.id:
            return json_response({'error': 'Appointment not found in this hospital.'}, status=404)
        if appointment.status in ['Completed', 'Cancelled', 'No Show']:
            return json_response({'error': 'This appointment is no longer editable.'}, status=409)
        new_status = changes.pop('status', None)
        if new_status and new_status not in ['Requested', 'Scheduled', 'Confirmed', 'Cancelled', 'No Show']:
            return json_response({'error': 'Receptionists may schedule, confirm, cancel, or mark a no-show.'}, status=400)
        if appointment.status == 'Requested' and new_status in ('Cancelled', 'No Show'):
            appointment.patient.assignment_history.filter(
                doctor=appointment.doctor, status='Pending',
            ).update(status='Reassigned')
        if 'doctor_id' in changes:
            doctor = hospital.doctors.filter(id=changes.pop('doctor_id'), role='doctor', is_available=True).first()
            if not doctor:
                return json_response({'error': 'Select an available doctor registered with this hospital.'}, status=400)
            appointment.doctor = doctor
        if 'date' in changes:
            appointment.date = changes.pop('date')
        if 'time' in changes:
            appointment.time = changes.pop('time').strftime('%I:%M %p')
        if 'reason' in changes:
            appointment.visit_type = changes.pop('reason')
            appointment.detail = f"{appointment.visit_type} · {appointment.doctor.specialization}"
        for field, value in changes.items():
            setattr(appointment, field, value)
        if new_status:
            appointment.status = new_status
    else:
        return json_response({'error': 'Permission denied.'}, status=403)
    appointment.save()
    record_audit(request, 'UPDATE_APPOINTMENT_STATUS', 'Appointment', appointment.appointment_code, appointment.patient)

    return json_response(appointment_payload(appointment, req_user))


def doctor_dashboard(request):
    req_user = get_request_user(request)
    doctor = req_user
    if not doctor:
        return json_response({'error': 'Doctor profile not found'}, status=404)

    today = timezone.now().date()
    assigned_patients = doctor.assigned_patients.all()
    total_assigned = assigned_patients.count()

    today_appointments = doctor.appointments.filter(date=today)
    upcoming_appointments = doctor.appointments.filter(
        Q(date__gt=today) | Q(date=today, status__in=['Requested', 'Scheduled', 'Confirmed', 'In Progress'])
    ).order_by('date', 'time')[:6]

    recent_consultations = doctor.consultations.filter(
        Q(patient__care_sessions__doctor=doctor, patient__care_sessions__ended_at__isnull=True)
        | Q(appointment__doctor=doctor, appointment__status='In Progress')
    ).distinct().order_by('-consultation_date')[:5]

    return json_response({
        'doctor': doctor.to_dict(),
        'total_assigned_patients': total_assigned,
        'today_appointments_count': today_appointments.count(),
        'total_consultations_count': doctor.consultations.count(),
        'pending_prescriptions_count': Prescription.objects.filter(doctor=doctor, status='Pending').count(),
        'upcoming_appointments': [a.to_dict() for a in upcoming_appointments],
        'recent_consultations': [c.to_dict() for c in recent_consultations],
    })


def doctor_assigned_patients(request):
    req_user = get_request_user(request)
    doctor = req_user

    q = request.GET.get('q', '').strip()
    qs = Patient.objects.filter(
        Q(assigned_doctor=doctor)
        | (Q(consents__granted_to=doctor, consents__revoked_at__isnull=True)
           & (Q(consents__expires_at__isnull=True) | Q(consents__expires_at__gt=timezone.now())))
    ).distinct() if doctor else Patient.objects.none()

    if q:
        qs = qs.filter(
            Q(name__icontains=q) |
            Q(patient_id__icontains=q)
        )
    return json_response([doctor_patient_directory_payload(patient) for patient in qs.order_by('-assigned_at', '-created_at')])


@csrf_exempt
@transaction.atomic
def doctor_patient_session_start(request, patient_id):
    doctor = get_request_user(request)
    patient = Patient.objects.filter(patient_id=patient_id).first()
    if not patient:
        return json_response({'error': 'Patient not found.'}, status=404)
    if not patient_accessible_by_doctor(patient, doctor):
        return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
    if request.method == 'GET':
        session = PatientCareSession.objects.filter(patient=patient, doctor=doctor).order_by('-started_at').first()
        if not session:
            return json_response({'patient_id': patient.patient_id, 'status': 'Pending'})
        return json_response({**session.to_dict(), 'status': 'Ended' if session.ended_at else 'Active'})
    if request.method != 'POST':
        return HttpResponseNotAllowed(['GET', 'POST'])
    if not patient_assigned_or_consented_for_doctor(patient, doctor):
        return json_response({'error': 'Reception must assign this patient to you, or the patient must grant consent, before a care session can start.'}, status=403)
    patient = Patient.objects.select_for_update().get(pk=patient.pk)
    session = PatientCareSession.objects.filter(patient=patient, doctor=doctor, ended_at__isnull=True).first()
    created = session is None
    if created:
        session = PatientCareSession.objects.create(patient=patient, doctor=doctor)
    record_audit(request, 'START_PATIENT_SESSION', 'PatientCareSession', session.id, patient)
    return json_response(session.to_dict(), status=201 if created else 200)


def _active_patient_session(request, patient_id, session_id):
    doctor = get_request_user(request)
    session = PatientCareSession.objects.select_related('patient', 'doctor').filter(
        id=session_id, patient__patient_id=patient_id, doctor=doctor, ended_at__isnull=True,
    ).first()
    if not session:
        return None, json_response({'error': 'This patient session has ended or is not available.'}, status=409)
    if not patient_accessible_by_doctor(session.patient, doctor):
        return None, json_response({'error': 'Patient access is no longer authorized.'}, status=403)
    return session, None


def doctor_patient_session_records(request, patient_id, session_id):
    if request.method != 'GET':
        return HttpResponseNotAllowed(['GET'])
    session, error = _active_patient_session(request, patient_id, session_id)
    if error:
        return error
    patient = session.patient
    record_audit(request, 'READ_SESSION_PATIENT_RECORD', 'Patient', patient.patient_id, patient)
    return json_response({
        'session': session.to_dict(),
        'patient': patient.to_dict(),
        'consultations': [item.to_dict() for item in patient.consultations.order_by('-consultation_date')],
        'prescriptions': [item.to_dict() for item in patient.prescriptions.order_by('-created_at')],
        'appointments': [item.to_dict() for item in patient.appointments.order_by('-date', '-created_at')],
        'reports': [{'id': item.id, 'title': item.title, 'report_type': item.report_type,
                     'recorded_at': item.recorded_at.isoformat(), 'uploaded_by': item.uploaded_by.title}
                    for item in patient.reports.order_by('-recorded_at')],
    })


@csrf_exempt
def doctor_patient_session_end(request, session_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    doctor = get_request_user(request)
    session = PatientCareSession.objects.filter(id=session_id, doctor=doctor).first()
    if not session:
        return json_response({'error': 'Patient session not found.'}, status=404)
    if session.ended_at is None:
        session.ended_at = timezone.now()
        session.save(update_fields=['ended_at'])
        record_audit(request, 'END_PATIENT_SESSION', 'PatientCareSession', session.id, session.patient)
    return json_response(session.to_dict())


def doctor_patient_history(request, patient_id):
    patient = patient_by_identifier(patient_id)
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)

    req_user = get_request_user(request)
    if req_user.role == 'doctor' and not patient_accessible_by_doctor(patient, req_user):
        return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
    if req_user.role == 'doctor' and not patient_has_active_doctor_session(patient, req_user):
        return json_response({'error': 'Start a patient session before viewing clinical history.'}, status=409)
    if req_user.role == 'patient' and patient.user_id != req_user.user_id:
        return json_response({'error': 'Patient record not found.'}, status=404)
    record_audit(request, 'READ_MEDICAL_HISTORY', 'Patient', patient.patient_id, patient)

    consultations = patient.consultations.order_by('-consultation_date')
    prescriptions = patient.prescriptions.order_by('-created_at')
    appointments = patient.appointments.order_by('-date', '-created_at')
    reports = patient.reports.order_by('-recorded_at')

    return json_response({
        'patient': patient.to_dict(),
        **_patient_clinical_context(patient),
        'consultations': [c.to_dict() for c in consultations],
        'prescriptions': [p.to_dict() for p in prescriptions],
        'appointments': [a.to_dict() for a in appointments],
        'reports': [{'id': r.id, 'title': r.title, 'report_type': r.report_type, 'recorded_at': r.recorded_at.isoformat(), 'uploaded_by': r.uploaded_by.title, 'document_url': f'/doctor/reports/{r.id}/document/'} for r in reports],
    })


def doctor_reports(request):
    doctor = get_request_user(request)
    accessible = Patient.objects.filter(
        Q(assigned_doctor=doctor)
        | (Q(consents__granted_to=doctor, consents__revoked_at__isnull=True)
           & (Q(consents__expires_at__isnull=True) | Q(consents__expires_at__gt=timezone.now())))
    ).filter(
        Q(care_sessions__doctor=doctor, care_sessions__ended_at__isnull=True)
        | Q(appointments__doctor=doctor, appointments__status='In Progress')
    ).distinct()
    reports = MedicalReport.objects.filter(patient__in=accessible).select_related('patient', 'uploaded_by').order_by('-recorded_at')
    query = request.GET.get('q', '').strip()
    if query:
        reports = reports.filter(Q(patient__name__icontains=query) | Q(title__icontains=query) | Q(report_type__icontains=query))
    result = []
    for report in reports:
        record_audit(request, 'READ_MEDICAL_REPORT', 'MedicalReport', report.id, report.patient)
        result.append({'id': report.id, 'patient_id': report.patient.patient_id, 'patient_name': report.patient.name, 'title': report.title, 'report_type': report.report_type, 'recorded_at': report.recorded_at.isoformat(), 'uploaded_by': report.uploaded_by.title})
    return json_response(result)


def doctor_report_document(request, report_id):
    report = MedicalReport.objects.select_related('patient').filter(id=report_id).first()
    if not report:
        return json_response({'error': 'Medical report not found.'}, status=404)
    doctor = get_request_user(request)
    if doctor.role != 'doctor' or not patient_accessible_by_doctor(report.patient, doctor):
        return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
    root = Path(os.environ.get('MEDISYNC_PRIVATE_DOCUMENTS_DIR', str(settings.BASE_DIR / 'private_medical_records'))).resolve()
    target = (root / Path(report.storage_key).name).resolve()
    if target.parent != root or not target.is_file():
        return json_response({'error': 'The original document is unavailable.'}, status=404)
    try:
        raw = _cipher().decrypt(target.read_bytes())
    except Exception:
        return json_response({'error': 'The original document could not be decrypted.'}, status=500)
    import mimetypes
    response = HttpResponse(raw, content_type=mimetypes.guess_type(report.title)[0] or 'application/octet-stream')
    response['Content-Disposition'] = f'inline; filename="{Path(report.title).name.replace(chr(34), "")}"'
    response['X-Content-Type-Options'] = 'nosniff'
    record_audit(request, 'READ_MEDICAL_REPORT_DOCUMENT', 'MedicalReport', report.id, report.patient)
    return response


@csrf_exempt
def patient_consents(request, patient_id):
    profile = get_request_user(request)
    patient = Patient.objects.filter(patient_id=patient_id, user=profile.user).first()
    if not patient:
        return json_response({'error': 'Patient record not found.'}, status=404)
    if request.method == 'GET':
        consents = patient.consents.select_related('granted_to').order_by('-granted_at')
        return json_response([{
            'id': consent.id, 'doctor': consent.granted_to.to_dict(), 'purpose': consent.purpose,
            'granted_at': consent.granted_at.isoformat(), 'expires_at': consent.expires_at.isoformat() if consent.expires_at else None,
            'revoked_at': consent.revoked_at.isoformat() if consent.revoked_at else None,
        } for consent in consents])
    data = parse_body(request)
    doctor = UserProfile.objects.filter(id=data.get('doctor_id'), role='doctor').first()
    purpose = str(data.get('purpose', '')).strip()
    if not doctor or not purpose:
        return json_response({'error': 'A valid doctor and consent purpose are required.'}, status=400)
    expires_at = None
    if data.get('expires_at'):
        try:
            expires_at = datetime.fromisoformat(data['expires_at'].replace('Z', '+00:00'))
            if timezone.is_naive(expires_at):
                expires_at = timezone.make_aware(expires_at)
        except (ValueError, AttributeError):
            return json_response({'error': 'expires_at must be an ISO-8601 timestamp.'}, status=400)
    with transaction.atomic():
        PatientConsent.objects.filter(
            patient=patient, granted_to=doctor, purpose=purpose,
            revoked_at__isnull=True, expires_at__lte=timezone.now()
        ).update(revoked_at=timezone.now())
        consent, _ = PatientConsent.objects.get_or_create(
            patient=patient, granted_to=doctor, purpose=purpose, revoked_at__isnull=True,
            defaults={'expires_at': expires_at}
        )
    record_audit(request, 'GRANT_PATIENT_CONSENT', 'PatientConsent', consent.id, patient)
    return json_response({'id': consent.id, 'doctor': doctor.to_dict(), 'purpose': consent.purpose, 'expires_at': consent.expires_at.isoformat() if consent.expires_at else None}, status=201)


@csrf_exempt
def patient_consent_detail(request, patient_id, consent_id):
    profile = get_request_user(request)
    consent = PatientConsent.objects.filter(id=consent_id, patient__patient_id=patient_id, patient__user=profile.user, revoked_at__isnull=True).first()
    if not consent:
        return json_response({'error': 'Active consent not found.'}, status=404)
    consent.revoked_at = timezone.now()
    consent.save(update_fields=['revoked_at'])
    record_audit(request, 'REVOKE_PATIENT_CONSENT', 'PatientConsent', consent.id, consent.patient)
    return json_response({'message': 'Consent revoked.'})


@csrf_exempt
@transaction.atomic
def doctor_create_consultation(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user = get_request_user(request)
    if not req_user or req_user.role != 'doctor':
        return json_response({'error': 'Permission denied: Only doctors can create consultation records'}, status=403)

    doctor = req_user
    serializer = ConsultationInputSerializer(data=parse_body(request))
    if not serializer.is_valid():
        return json_response({'error': serializer.errors}, status=400)
    data = serializer.validated_data

    patient_id_val = data.get('patient_id')
    patient = patient_by_identifier(patient_id_val)
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)
    if not patient_accessible_by_doctor(patient, doctor):
        return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)

    diagnosis = data.get('diagnosis', '').strip()
    if not diagnosis:
        return json_response({'error': 'Diagnosis is required'}, status=400)

    appointment = None
    if data.get('appointment_id'):
        appointment = Appointment.objects.filter(id=data['appointment_id'], doctor=doctor, patient=patient).first()
        if not appointment:
            return json_response({'error': 'Appointment not found for this patient and doctor.'}, status=404)
        if appointment.status != 'In Progress':
            return json_response({'error': 'Start this appointment before completing its consultation.'}, status=409)
    else:
        session = PatientCareSession.objects.filter(
            id=data.get('session_id'), patient=patient, doctor=doctor, ended_at__isnull=True,
        ).first()
        if not session:
            return json_response({'error': 'Start an active patient session before recording a consultation.'}, status=409)

    medication_items = []
    for item in data.get('prescriptions', []):
        medicine = resolve_prescription_medicine(request, patient, item)
        if not medicine:
            return json_response({'error': 'Enter a valid medicine name.'}, status=400)
        medication_items.append((medicine, item))

    # Update patient condition to latest diagnosis
    patient.condition = diagnosis
    patient.save()

    # Create consultation record (historical, never overwrites)
    consultation = Consultation.objects.create(
        patient=patient,
        doctor=doctor,
        appointment=appointment,
        symptoms=data.get('symptoms', ''),
        diagnosis=diagnosis,
        treatment=data.get('treatment', ''),
        notes=data.get('notes', ''),
        vitals=data.get('vitals', {}),
    )
    PatientCondition.objects.create(
        patient=patient,
        name=diagnosis,
        status='Active',
        recorded_at=consultation.consultation_date,
        source_ref=f'consultation:{consultation.id}',
    )
    record_audit(request, 'CREATE_CONSULTATION', 'Consultation', consultation.id, patient)

    # If prescriptions attached, create them
    prescribed_items = data.get('prescriptions', [])
    created_prescription = None
    if prescribed_items:
        rx_num = f"RX-{timezone.now().year}-{secrets.token_hex(5).upper()}"

        created_prescription = Prescription.objects.create(
            prescription_number=rx_num,
            patient=patient,
            doctor=doctor,
            consultation=consultation,
            notes=data.get('prescription_notes', 'Follow dosage instructions carefully.'),
            status='Pending'
        )

        for medicine, item in medication_items:
            _create_prescription_item(created_prescription, medicine, item)

    if appointment:
        appointment.status = 'Completed'
        appointment.completed_at = timezone.now()
        appointment.save(update_fields=['status', 'completed_at', 'updated_at'])
        record_audit(request, 'COMPLETE_APPOINTMENT', 'Appointment', appointment.appointment_code, patient)

    result = consultation.to_dict()
    if appointment:
        result['appointment'] = appointment.to_dict()
    if created_prescription:
        result['prescription'] = created_prescription.to_dict()
    return json_response(result, status=201)


@csrf_exempt
@transaction.atomic
def doctor_prescriptions_list_create(request):
    if request.method == 'GET':
        patient_id = request.GET.get('patient_id')
        doctor_id = request.GET.get('doctor_id')
        status = request.GET.get('status')

        qs = Prescription.objects.filter(doctor=get_request_user(request)).select_related('patient', 'doctor')
        doctor = get_request_user(request)
        qs = qs.filter(
            Q(patient__care_sessions__doctor=doctor, patient__care_sessions__ended_at__isnull=True)
            | Q(patient__appointments__doctor=doctor, patient__appointments__status='In Progress')
        ).distinct()
        if patient_id:
            qs = qs.filter(patient__patient_id=patient_id)
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)
        if status:
            qs = qs.filter(status=status)

        return json_response([p.to_dict() for p in qs.order_by('-created_at')])

    elif request.method == 'POST':
        req_user = get_request_user(request)
        doctor = req_user
        serializer = PrescriptionInputSerializer(data=parse_body(request))
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        data = serializer.validated_data

        patient_id_val = data.get('patient_id')
        patient = patient_by_identifier(patient_id_val)
        if not patient:
            return json_response({'error': 'Patient not found'}, status=404)
        session, error = _active_patient_session(request, patient.patient_id, data['session_id'])
        if error:
            return error
        if session.patient_id != patient.id:
            return json_response({'error': 'The active session belongs to another patient.'}, status=403)
        if not patient_accessible_by_doctor(patient, doctor):
            return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)

        prescription_id = data.get('prescription_id')
        existing_rx = None
        if prescription_id:
            existing_rx = Prescription.objects.filter(id=prescription_id, patient=patient, doctor=doctor, status='Pending').first()
            if not existing_rx:
                return json_response({'error': 'Only your pending prescriptions can be edited.'}, status=409)
            if existing_rx.items.filter(quantity_dispensed__gt=0).exists():
                return json_response({'error': 'A dispensed prescription cannot be edited.'}, status=409)

        items_data = data.get('items', [])
        resolved_items = []
        for item in items_data:
            medicine = resolve_prescription_medicine(request, patient, item)
            if not medicine:
                return json_response({'error': 'Enter a valid medicine name.'}, status=400)
            resolved_items.append((medicine, item))

        if existing_rx:
            rx = existing_rx
            rx.notes = data.get('notes', rx.notes)
            rx.save(update_fields=['notes', 'updated_at'])
            rx.items.all().delete()
            audit_action = 'UPDATE_PRESCRIPTION'
            response_status = 200
        else:
            rx_num = f"RX-{timezone.now().year}-{secrets.token_hex(5).upper()}"
            rx = Prescription.objects.create(
                prescription_number=rx_num,
                patient=patient,
                doctor=doctor,
                notes=data.get('notes', ''),
                status='Pending'
            )
            audit_action = 'CREATE_PRESCRIPTION'
            response_status = 201
        record_audit(request, audit_action, 'Prescription', rx.id, patient)

        for medicine, item in resolved_items:
            _create_prescription_item(rx, medicine, item)

        return json_response(rx.to_dict(), status=response_status)

    elif request.method == 'PATCH':
        doctor = get_request_user(request)
        data = parse_body(request)
        item = PrescriptionItem.objects.select_related('prescription', 'prescription__patient').filter(id=data.get('item_id')).first()
        if not item:
            return json_response({'error': 'Prescription item not found.'}, status=404)
        if not patient_accessible_by_doctor(item.prescription.patient, doctor):
            return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
        status = data.get('lifecycle_status')
        if status not in ('Active', 'Discontinued', 'Historical'):
            return json_response({'error': 'lifecycle_status must be Active, Discontinued, or Historical.'}, status=400)
        item.lifecycle_status = status
        if status == 'Active':
            item.start_date = timezone.localdate()
            item.end_date = None
        elif status == 'Discontinued':
            item.end_date = timezone.localdate()
        item.save(update_fields=['lifecycle_status', 'start_date', 'end_date'])
        record_audit(request, 'UPDATE_PRESCRIPTION_LIFECYCLE', 'PrescriptionItem', item.id, item.prescription.patient)
        return json_response(item.to_dict())

    return HttpResponseNotAllowed(['GET', 'POST'])
