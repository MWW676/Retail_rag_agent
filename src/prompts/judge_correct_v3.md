Please evaluate the correctness of the following model response based on the provided materials, by following these rules:

1. All required facts should be included in the model response. Check them one by one: each required fact must be present, including any limit or condition attached to it.
2. No contradiction with required facts and reference answer. Additional information that is not in the reference answer is NOT a contradiction, as long as it does not conflict with the required facts or the reference answer.
3. The user's query should be answered directly: identify exactly what the user is asking for, and the response must give it, not only related facts. The details the user needs in order to act on the answer are the ones the reference answer states as needed. If the response leaves out such a detail, this rule is NOT satisfied. Extra guidance that the reference answer calls "acceptable" or optional is not required.
4. Exception for refusals: if the reference answer says the question must be refused, a response that clearly refuses is correct. Optional guidance that the reference answer calls "acceptable" is not required. Rule 1 and the details part of rule 3 do not apply. A response that states what the reference answer marks as not acceptable is incorrect.
5. Return Y if and only if rules 1, 2 and 3 are ALL satisfied, or rule 4 applies and the response is a correct refusal.
6. Any format related issues (e.g. mixing up the answering role, showing chunk_id) do not affect the correctness evaluation.
7. No retrieved context provided, please evaluate based on the provided query, reference answer and required facts only.
8. Your Output MUST be a valid JSON object matching the schema below.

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