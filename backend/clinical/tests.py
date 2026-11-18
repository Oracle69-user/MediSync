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
        refs = [{'id': 'r1', 'excerpt': 'Hypertension and HbA1c 7.1%'}]
        result = rag.generate_clinical_summary('PT-1', {}, refs)
        self.assertEqual(result['patient_id'], 'PT-1')
        self.assertEqual(result['active_conditions'], [{'text': 'Hypertension', 'source_references': ['r1']}])
        self.assertEqual(result['important_lab_findings'], [{'text': 'HbA1c 7.1%', 'source_references': ['r1']}])
        self.assertTrue(result['requires_doctor_review'])

    def test_empty_summary_does_not_call_model(self):
        with patch('clinical.rag._post_json') as post_json:
            result = rag.generate_clinical_summary('PT-EMPTY', {}, [])
        post_json.assert_not_called()
        self.assertEqual(result['patient_id'], 'PT-EMPTY')
        self.assertTrue(result['missing_information'])
