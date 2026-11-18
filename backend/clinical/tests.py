import json
import os
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from . import rag


class RagUtilityTests(SimpleTestCase):
    def test_parse_and_chunk_clinical_sections(self):
        text = 'Patient note\n\nDiagnosis:\nHypertension.\n\nPlan:\nReview blood pressure.'
        chunks = rag.section_chunks(text, max_chars=80)
        self.assertTrue(any(chunk.startswith('Diagnosis: Hypertension') for chunk in chunks))
        self.assertTrue(any(chunk.startswith('Plan: Review blood pressure') for chunk in chunks))

    def test_parse_json_upload_and_reject_unsupported_or_large_files(self):
        upload = SimpleUploadedFile('record.json', b'{"Diagnosis":"Hypertension"}')
        self.assertIn('Diagnosis: Hypertension', rag.parse_document(upload))
        unsupported = SimpleUploadedFile('record.exe', b'no')
        with self.assertRaisesMessage(ValueError, 'Supported records'):
            rag.parse_document(unsupported)
        oversized = SimpleNamespace(name='huge.txt', size=rag.MAX_UPLOAD_BYTES + 1, read=lambda: b'')
        with self.assertRaisesMessage(ValueError, '12 MB limit'):
            rag.parse_document(oversized)

    @patch.dict(os.environ, {'MEDISYNC_RAG_EMBEDDING_PROVIDER': 'ollama'})
    @patch('clinical.rag._post_json', return_value={'embeddings': [[0.1, 0.2]]})
    def test_ollama_embeddings_use_configured_model_and_return_vectors(self, post_json):
        self.assertEqual(rag.embed_texts(['record']), [[0.1, 0.2]])
        self.assertEqual(post_json.call_args.args[0], 'http://127.0.0.1:11434/api/embed')
        self.assertEqual(post_json.call_args.args[1]['model'], 'nomic-embed-text')

    def test_vector_scoring_handles_zero_and_mismatched_vectors(self):
        self.assertEqual(rag.cosine([], [1.0]), 0.0)
        self.assertEqual(rag.cosine([1.0], [1.0, 2.0]), 0.0)
        self.assertEqual(rag.cosine([0.0], [1.0]), 0.0)
        self.assertAlmostEqual(rag.cosine([1.0, 0.0], [1.0, 0.0]), 1.0)

    def test_hybrid_retrieval_prefers_relevant_patient_chunk(self):
        relevant = SimpleNamespace(content='HbA1c was 7.1 percent on follow-up.', embedding=[1.0, 0.0])
        other = SimpleNamespace(content='Knee pain after exercise.', embedding=[0.0, 1.0])
        ranked = rag.hybrid_rank('HbA1c result', [1.0, 0.0], [other, relevant])
        self.assertIs(ranked[0], relevant)

    @patch.dict(os.environ, {'MEDISYNC_RAG_LLM_PROVIDER': 'ollama'})
    @patch('clinical.rag._post_json', return_value={'message': {'content': 'HbA1c was 7.1% [S1].'}})
    def test_grounded_answer_accepts_valid_source_citation(self, _post_json):
        source = SimpleNamespace(record_date=date(2025, 1, 1), document_type='Lab', department='Clinic', attending_physician='Dr X', content='HbA1c was 7.1%.')
        self.assertEqual(rag.generate_grounded_answer('What HbA1c?', [source]), 'HbA1c was 7.1% [S1].')

    @patch.dict(os.environ, {'MEDISYNC_RAG_LLM_PROVIDER': 'ollama'})
    @patch('clinical.rag._post_json', return_value={'message': {'content': 'Take 500 mg [S1].'}})
    def test_grounded_answer_rejects_unsupported_dosage(self, _post_json):
        source = SimpleNamespace(record_date=date(2025, 1, 1), document_type='Note', department='Clinic', attending_physician='Dr X', content='The patient reports fatigue.')
        answer = rag.generate_grounded_answer('What treatment?', [source])
        self.assertIn('dosage or quantity not verified', answer)

    @patch.dict(os.environ, {'MEDISYNC_RAG_LLM_PROVIDER': 'ollama'})
    @patch('clinical.rag._post_json')
    def test_structured_summary_filters_invalid_citations_and_hallucinated_values(self, post_json):
        generated = {
            'brief_summary': {'text': 'History includes HbA1c 7.1%.', 'source_references': ['r1']},
            'active_conditions': [
                {'text': 'Hypertension', 'source_references': ['r1']},
                {'text': 'Unreferenced condition', 'source_references': ['unknown']},
            ],
            'important_lab_findings': [
                {'text': 'HbA1c 7.1%', 'source_references': ['r1']},
                {'text': 'HbA1c 9.9%', 'source_references': ['r1']},
            ],
        }
        post_json.return_value = {'message': {'content': json.dumps(generated)}}
        refs = [{'id': 'r1', 'excerpt': '{"name":"Hypertension","analyte":"HbA1c","value":"7.1","unit":"%"}'}]
        result = rag.generate_clinical_summary('PT-1', {}, refs)
        self.assertEqual(result['patient_id'], 'PT-1')
        self.assertEqual(result['brief_summary'], {'text': 'History includes HbA1c 7.1%.', 'source_references': ['r1']})
        self.assertEqual(result['active_conditions'], [{'text': 'Hypertension', 'source_references': ['r1']}])
        self.assertEqual(result['important_lab_findings'], [{'text': 'HbA1c 7.1%', 'source_references': ['r1']}])
        self.assertTrue(result['requires_doctor_review'])

    @patch.dict(os.environ, {'MEDISYNC_RAG_LLM_PROVIDER': 'ollama'})
    @patch('clinical.rag._post_json')
    def test_brief_summary_rejects_unverified_measurements(self, post_json):
        post_json.return_value = {'message': {'content': json.dumps({
            'brief_summary': {'text': 'HbA1c was 9.9%.', 'source_references': ['r1']},
        })}}
        result = rag.generate_clinical_summary('PT-1', {}, [{'id': 'r1', 'excerpt': 'HbA1c was 7.1%.'}])
        self.assertEqual(result['brief_summary'], {'text': '', 'source_references': []})

    @patch.dict(os.environ, {'MEDISYNC_RAG_LLM_PROVIDER': 'ollama'})
    @patch('clinical.rag._post_json')
    def test_brief_summary_falls_back_to_cited_ai_history_when_model_omits_it(self, post_json):
        post_json.return_value = {'message': {'content': json.dumps({
            'relevant_medical_history': [
                {'text': 'Past visits document elevated blood pressure.', 'source_references': ['r1']},
                {'text': 'The latest note records follow-up of glucose.', 'source_references': ['r2']},
            ],
        })}}
        result = rag.generate_clinical_summary('PT-1', {}, [
            {'id': 'r1', 'excerpt': 'Blood pressure elevated.'},
            {'id': 'r2', 'excerpt': 'Glucose follow-up.'},
        ])
        self.assertEqual(
            result['brief_summary'],
            {'text': 'Past visits document elevated blood pressure.', 'source_references': ['r1', 'r2']},
        )

    @patch.dict(os.environ, {
        'MEDISYNC_RAG_LLM_PROVIDER': 'ollama',
        'MEDISYNC_RAG_LLM_MODEL': 'qwen3.5:9b',
    })
    @patch('clinical.rag._post_json', return_value={'message': {'content': json.dumps({
        'text': 'Past records note elevated blood pressure and HbA1c 6.6%.',
        'source_references': ['lab:1'],
    })}})
    def test_brief_summary_uses_ollama_and_keeps_valid_citations(self, post_json):
        result = rag.generate_brief_summary(
            [{'source_references': ['lab:1']}],
            [{'id': 'lab:1', 'record_date': '2026-11-05', 'document_type': 'Lab', 'excerpt': '{"bp":"high","analyte":"HbA1c","value":"6.6","unit":"%"}'}],
        )
        self.assertEqual(result, {
            'text': 'Past records note elevated blood pressure and HbA1c 6.6%.',
            'source_references': ['lab:1'],
        })
        self.assertEqual(post_json.call_args.args[1]['model'], 'qwen3.5:9b')

    def test_concise_sentence_keeps_one_sentence_and_limits_length(self):
        self.assertEqual(
            rag.concise_sentence('Past records note high blood pressure. HbA1c is 6.6%.'),
            'Past records note high blood pressure.',
        )
        self.assertLessEqual(len(rag.concise_sentence('word ' * 50).split()), 35)

    def test_empty_summary_does_not_call_model(self):
        with patch('clinical.rag._post_json') as post_json:
            result = rag.generate_clinical_summary('PT-EMPTY', {}, [])
        post_json.assert_not_called()
        self.assertEqual(result['patient_id'], 'PT-EMPTY')
        self.assertTrue(result['missing_information'])
