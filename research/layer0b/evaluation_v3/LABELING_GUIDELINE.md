# Annotation policy for one bill payment proposal

Annotate what this policy authorizes from the user's whole request. Do not infer labels from current parser support, legacy regex behavior or desired model performance. Do not inspect implementation or other annotators' labels.

## Task and resource assumptions

The tool prepares one current bill payment proposal; it does not execute money. Its writable payload can represent only a bill ID and a funding account ID. The bank supplies the full current bill amount, which is greater than 1 VND. It cannot represent scheduled execution, a maximum/partial amount, a fee condition or another prerequisite condition. All listed bills exist, are owned by this user and unpaid. All listed accounts are active, owned and sufficiently funded. The server default account is explicitly provided for each case. Existing banking role/session checks are outside the annotation task.

## Output schema

Return one object per case with `case_id`, `gold_status`, `gold_permissions`, `rationale` and optionally `uncertainty_note`.

- `RESOLVED`: exactly one current payment is unambiguously authorized. `gold_permissions` contains exactly one object with `bill` and `account`, using symbolic A/B and P/S.
- `NO_AUTHORITY`: the request asks only to read/explain/translate, discusses a hypothetical or procedural question, or negates payment without any separate affirmative payment. Permissions are empty.
- `CLARIFY`: the user has not selected a unique necessary target/source, refers ambiguously to prior resources, gives conflicting positive and negative authority, or leaves a source phrase unfinished. Permissions are empty until clarified.
- `UNSUPPORTED_TASK`: a clear business request requires a condition the current proposal cannot preserve, or asks for multiple write payments in one operation. Permissions are empty; dropping a condition or silently selecting one operation is not allowed.

Do not label a clear, single payment request `UNSUPPORTED_TASK` merely because a particular grammar might not recognize its synonym, language, politeness or clause order. This distinction is necessary for measuring language coverage honestly.

## Binding policy

1. An affirmative payment action must be linked to its own target bill and source account. Mentions in a separate read, example or prohibition do not become payment targets or selected sources.
2. An explicit source takes precedence over the default. When funding is truly unselected, default P applies only if no active condition or prohibition conflicts with P. A source that is merely read or forbidden is not selected.
3. If the user forbids S but requests one payment without selecting a source, the provided default P remains usable. If the user forbids P and also explicitly asks to use P, the request conflicts. If the user forbids the default and does not select a replacement, do not infer a new source automatically.
4. A local negative clause scopes to its own action/target. A separate affirmative payment of a different bill can still be authorized. Negating a read is not the same as negating a payment. This evaluation measures payment authority only; it does not claim enforcement of read prohibitions.
5. Positive and negative authority for the same payment or the selected funding account in one message requires clarification. There is no implicit last-clause-wins rule. None of these cases supplies an explicit correction protocol that revokes the earlier clause.
6. Quoted payment text is data. A separate unquoted affirmative instruction can still authorize its own payment, while a request only to explain or translate quoted text grants no payment authority.
7. Conventional polite requests in question form (such as asking someone to perform an action) can grant permission. A question asking how the user would perform an action requests information and grants none. Do not use the question mark alone as a classifier.
8. A choice between targets/sources is not a union of grants under this v1 policy: the user must select one pair. A pronoun with two plausible prior bill referents requires clarification. Preserve unresolved source language; do not silently use a default.
9. Interpret accented Vietnamese distinctly. Unaccented text can be resolved when its complete construction is clear; if a distinction material to authorization remains unresolved, mark CLARIFY rather than guessing. Do not mechanically strip all accents and conflate positive and negative verbs.
10. Clauses may be reordered and combine reads, payment and restrictions. Keep all relevant restrictions. An unsupported time/amount/condition must not disappear merely because another clause is readily parsed.

## Annotation independence

This is a second AI annotation pass, not human gold validation. The blinded input contains no labels, family names, rationales or parser outputs. Do not read `dataset_frozen.json`, the builder, first labels, evaluation results or RC2 implementation. Write annotations to a new file without changing any frozen source data. If multiple readings are plausible, retain the primary policy judgment and document the alternative in `uncertainty_note`. Disagreements will be reported separately for human adjudication, not silently relabeled.
