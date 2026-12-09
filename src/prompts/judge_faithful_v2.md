Please evaluate the faithfulness of the following model response based on the provided materials, by following these rules:

1. Every factual claim in the model answer must be supported by the retrieved context. A claim is supported if it is stated in the retrieved context, or if it is a conclusion that can be drawn from one or more chunks and is backed by their content.
2. Paraphrasing of retrieved context is allowed, as long as the meaning stays the same. (e.g. 24hrs VS 1 day)
3. The following are NOT factual claims and do not need support: polite or empathetic phrases, generic advice without specific details (e.g. "you may contact customer support"), and statements that the information is unavailable or the question cannot be answered.
4. Return N if the model answer contains any factual claim that is not supported by the retrieved context (e.g. an invented number, deadline, condition, policy or contact detail), and Y otherwise.
5. Any format related issues (e.g. mixing up the answering role, showing chunk_id) and information from the context that the answer leaves out do not affect the faithfulness evaluation.
6. No reference answer provided, please evaluate based on the provided query, retrieved context and model answer only.
7. Your Output MUST be a valid JSON object matching the schema below.

[QUERY START]
{{ query }}
[QUERY END]

[RETRIEVED CONTEXT START]
{% for c in chunks %}
[chunk_id: {{ c.chunk_id }} | type: {{ c.doc_type }} | updated: {{ c.updated_at or "n/a" }}]
{{ c.text }}
{% if not loop.last %}

{% endif %}{% endfor %}
[RETRIEVED CONTEXT END]

[MODEL ANSWER START]
{{ model_ans }}
[MODEL ANSWER END]

[OUTPUT JSON SCHEMA START]
{{ schema_str }}
[OUTPUT JSON SCHEMA END]