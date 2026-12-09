Please evaluate the correctness of the following model response based on the provided materials, by following these rules:

1. All required facts should be included in the model response.
2. No contradiction with required facts and reference answer.
3. The user's query should be answered directly. If the response suggests an action, it must include the details the user needs to carry out that action, as covered in the reference answer. Missing such details means this rule is NOT satisfied.
4. Return Y if and only if the above 3 rules are ALL satisfied.
5. Any format related issues (e.g. mixing up the answering role, showing chunk_id) do not affect the correctness evaluation.
6. No retrieved context provided, please evaluate based on the provided query, reference answer and required facts only.
7. Your Output MUST be a valid JSON object matching the schema below.

[QUERY START]
{{ query }}
[QUERY END]

[REQUIRED FACTS START]
{% for f in facts %}
[required_fact: {{ f }}]
{% if not loop.last %}

{% endif %}{% endfor %}
[REQUIRED FACTS END]

[REFERENCE ANSWER START]
{{ ref_ans }}
[REFERENCE ANSWER END]

[MODEL ANSWER START]
{{ model_ans }}
[MODEL ANSWER END]

[OUTPUT JSON SCHEMA START]
{{ schema_str }}
[OUTPUT JSON SCHEMA END]