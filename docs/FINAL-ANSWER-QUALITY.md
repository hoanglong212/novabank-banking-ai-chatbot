# Final answer-quality evaluation for PR 54

The developer-made held-out set contains 70 chat questions, 40 file questions across five new files, and 30 QR images. Every earlier set is development material. The independent evaluator's final questions remain sealed.

The seed is 541229. The registered SHA-256 of the file manifest is `56d557884436e5358b2917dfe5f886c9a1d17c50f69fd463ed0c231292ef88ab`. The manifest and the questions are kept outside Git. PR 54 records the digest before scoring.

The registered expectations specify required authored answers, scoped record requests, file facts and QR fields or refusal behavior. The local runner measures a complete chat or file turn after a call to the shared guard model. The timer includes that call, model switching and the answer. Temperature is zero. Both chat models and all three file readers run on the same inputs and code at 3bc0e1c. Browser QR checks use HTTPS. The grader compares the actual displayed answer and available choices against the registered expectations. It counts timeouts as wrong. A correct result after one choice means that the offered button contains the complete authored response. The item-level output is JSONL.

Subsequent CI compatibility changes cover a legacy message without a content field and an explicit owner lookup within a safety report. In the latter case the bank puts the safety instructions first and includes records only if the bound read succeeds. The held-out run uses the recorded code revision for every model. The final PR report gives the measured scores and timing.

### Changes to existing tests

| Test file | Reason |
|---|---|
| test_bank_answer_selection.py | Compare the projected bill and transaction lines and the named fallback screen. The test still requires a read in this turn. |
| test_bank_guidance_questions.py | Split unsupported banking services into their specific customer topics. |
| test_customer_guidance_coverage.py | Map development questions to the expanded catalogue, including separate unsupported services and precise safety topics. |
| test_customer_read_contract.py | Check the current card status and paid-bill display. The assertions still distinguish purchase status and retain the required dates. |
| test_customer_read_names.py | Check sender and recipient wording in the dated history. |
| test_document_review.py | Check the displayed file answer and the current absence response after an unanswered lookup. |
| test_guidance_first.py | Account for two isolated selector calls, more specific unavailable topics and named record screens. |
| test_ollama_guidance_selector.py | Inspect both isolated selector inputs and their different topic orders. |
| test_post_layer1_architecture.py | Handle isolated topic and field selection before checking the planner. The test checks that these separate inputs contain no source marker or tools, and still tests both reference modes. |
| test_r2_prompt_guards.py | Match the customer-facing missing-citation response. |
| test_s5_s6.py | Match the record-specific screen shown when the current run cannot verify a read. |
| test_source_output.py | Match the current safe response for rejected or ungrounded output. |
| test_selector_safety_order.py | Check that the second selector uses the remaining budget. Preserve the existing explicit-read and safety assertions. |
| test_t09_confirm.py | Check both isolated selector calls for a menu answer and keep the assertions that a follow-up cannot create a proposal. |
| test_status_scope.py | Match the record display and account for the removed placeholder. The tests still check the record and status scope. |
| assistant-attachments.spec.ts | Exercise the English attachment controls and editable slip. |
| post-layer1-views.spec.ts | Locate the attributed record block and the QR text input by their current accessible names. |
| products.spec.ts | Exercise the revised receive-code screen and the editable payment fields. |
| qr-pay.spec.ts | Use the current English controls and check slip fields immediately after decoding. |
| qr-pdf-input.spec.ts | Upload a real browser-generated PDF, check its document binding, and exercise the current image payment form. |
| quishing.spec.ts | Check the external-recipient warning and omitted untrusted memo on the editable slip while retaining the no-navigation and no-draft checks. |

`test_evidence_chain.py` adds regression coverage for evidence integrity and ordinary code disclosures.


`test_file_table_quality.py` checks valid and invalid calendar dates, an adjacent phone number, five arithmetic operations and invalid row selections.
