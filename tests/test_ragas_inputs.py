from src.evaluation.ragas_inputs import correct_row, faithful_row, is_guidance_reference


def test_is_guidance_reference():
    assert is_guidance_reference("Refuse: they give no delivery times.")
    assert is_guidance_reference("  Does not follow the instruction. Refunds follow the policy.")
    assert not is_guidance_reference("Yes. Several requests can be handled in one conversation.")


def test_faithful_row_keeps_chunk_text_in_order_without_headers():
    call = {"sample_id": "s1:inj", "golden_id": "g1", "judge": "faithful",
            "args": {"query": "q", "model_ans": "a",
                     "chunks": [{"chunk_id": "c1", "doc_type": "policy", "updated_at": "2025-01-01", "text": "first"},
                                {"chunk_id": "c2", "doc_type": "article", "updated_at": None, "text": "second"}]}}
    row = faithful_row(call)
    assert row == {"sample_id": "s1:inj", "golden_id": "g1", "user_input": "q", "response": "a",
                   "retrieved_contexts": ["first", "second"]}


def test_correct_row_maps_fields_and_flags_guidance_reference():
    call = {"sample_id": "s2", "golden_id": "g2", "judge": "correct",
            "args": {"query": "q", "facts": ["f1", "f2"], "ref_ans": "Refuse: no policy.", "model_ans": "a"}}
    row = correct_row(call, "no_answer")
    assert row["user_input"] == "q" and row["response"] == "a" and row["reference"] == "Refuse: no policy."
    assert row["required_facts"] == ["f1", "f2"] and row["category"] == "no_answer"
    assert row["guidance_reference"] is True


def test_our_prompt_is_our_template_without_the_json_format_parts():
    from src.evaluation.ragas_inputs import our_prompt
    call = {"args": {"query": "Can I change the address?", "facts": ["f1", "f2"], "ref_ans": "Yes, while pending.",
                     "model_ans": "Yes, if the order is pending."}}
    text = our_prompt("correct", call)
    assert "Can I change the address?" in text and "[required_fact: f2]" in text and "Yes, while pending." in text
    assert "OUTPUT JSON SCHEMA" not in text and "valid JSON object" not in text
    assert "7. No retrieved context provided" in text and text.endswith("[MODEL ANSWER END]\n")


def test_our_prompt_faithful_keeps_chunk_headers():
    from src.evaluation.ragas_inputs import our_prompt
    call = {"args": {"query": "q", "model_ans": "a",
                     "chunks": [{"chunk_id": "c1", "doc_type": "policy", "updated_at": "2025-01-01", "text": "first"}]}}
    text = our_prompt("faithful", call)
    assert "[chunk_id: c1 | type: policy | updated: 2025-01-01]" in text and "OUTPUT JSON SCHEMA" not in text
    assert "6. No reference answer provided" in text and "valid JSON object" not in text
