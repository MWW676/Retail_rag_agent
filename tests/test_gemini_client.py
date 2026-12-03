from src.models.errors import *
from src.models.gemini_client import GeminiClient

def test_gemini_successful_resp(mock_gemini_client):
    client = GeminiClient(api_key='fake', llm_model="fake")
    response = client.generate_text(user_msg="fake", sys_instructions="fake", temperature=0)
    assert isinstance(response, dict)
    assert response["status"] == "SUCCESS"
    assert response["metadata"]["token_used"]["total_token_count"] == 1413

def test_generate_text_strips_json_fence(mock_gemini_client, mock_gemini_response):
    mock_gemini_response.text = '```json\n{"answer": "ok", "cited_chunk_ids": [], "refused": false}\n```'

    client = GeminiClient(api_key='fake', llm_model="fake")
    response = client.generate_text(user_msg="fake", sys_instructions="fake", temperature=0)

    assert response["status"] == "SUCCESS"
    assert response["result"]["answer"] == "ok"

def test_gemini_illegal_json_resp(mock_gemini_client, mock_gemini_response):
    mock_gemini_response.text = '''
    {"answer": "ok", 
    "cited_chunk_ids": ["01_how_to_cancel_an_order.md-How to cancel an order-0"], 
    "refused": False}
    '''

    client = GeminiClient(api_key='fake', llm_model="fake")
    response = client.generate_text(user_msg="fake", sys_instructions="fake", temperature=0)

    assert response["status"] == "ERROR"
    assert response["error"] == "Failed to parse JSON from model response."
    mock_gemini_client.models.generate_content.assert_called_once()

def test_resume_after_503_once(mock_gemini_client, mock_gemini_response):
    side_effects = [ServerError(code=503,response_json={"Message": "overloaded."}), mock_gemini_response]

    mock_gemini_client.models.generate_content.side_effect = side_effects
    client = GeminiClient(api_key='fake', llm_model="fake")
    response = client.generate_text(user_msg="fake", sys_instructions="fake", temperature=0)

    assert response["status"] == "SUCCESS"
    assert mock_gemini_client.models.generate_content.call_count == 2

def test_persistent_503_error(mock_gemini_client):
    mock_gemini_client.models.generate_content.side_effect = ServerError(code=503,response_json={"Message": "overloaded."})
    client = GeminiClient(api_key='fake', llm_model="fake")
    response = client.generate_text(user_msg="fake", sys_instructions="fake", temperature=0)

    assert response["status"] == "ERROR"
    assert "503" in response["error"]
    assert response["error_type"] == SERVER_ERROR
    assert mock_gemini_client.models.generate_content.call_count == 4

def test_401_error(mock_gemini_client):
    mock_gemini_client.models.generate_content.side_effect = ClientError(code=401, response_json={
        "Message": "Client Error."})
    client = GeminiClient(api_key='fake', llm_model="fake")
    response = client.generate_text(user_msg="fake", sys_instructions="fake", temperature=0)

    assert response["status"] == "ERROR"
    assert response["error_type"] == CLIENT_ERROR
    mock_gemini_client.models.generate_content.assert_called_once()
