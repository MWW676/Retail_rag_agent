import pytest
from src.core.models import Chunk
from google.genai import types
from unittest.mock import MagicMock, patch

@pytest.fixture(autouse=True)
def skip_mock_sleep(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)

@pytest.fixture
def sample_chunks():
    res = []
    for i in range(5):
        chunk = Chunk(
            chunk_id=f"test_{i}",
            text="test",
            section="test",
            source="test",
            doc_type="policy",
            updated_at="1900-12-31"
        )
        res.append((chunk, 0.5))

    return res

@pytest.fixture
def mock_gemini_response():
    """
    Mocks the underlying Google GenAI response object.
    Matches the structure used in GeminiClient: response.text and response.usage_metadata
    """
    mock_resp = MagicMock()
    mock_resp.text = '''
    {"answer": "ok", 
    "cited_chunk_ids": ["01_how_to_cancel_an_order.md-How to cancel an order-0"], 
    "refused": false}
    '''
    mock_resp.usage_metadata = types.GenerateContentResponseUsageMetadata(
        candidates_token_count=163,
        prompt_token_count=769,
        prompt_tokens_details=[{"modality": "TEXT", "token_count": 769}],
        thoughts_token_count=481,
        total_token_count=1413
    )

    return mock_resp

@pytest.fixture
def mock_gemini_client(mock_gemini_response):
    with patch("src.models.gemini_client.genai.Client") as mock_genai:
        mock_instance = mock_genai.return_value
        mock_instance.models.generate_content.return_value = mock_gemini_response

        yield mock_instance