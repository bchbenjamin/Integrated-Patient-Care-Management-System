# Model training and evaluation

All training is performed in the temporary, isolated Ease Health workspace on the Oracle VM. It does not use AWARESPAN datasets, checkpoints, Python environments or training processes. No real patient records are permitted in training data.

## Local language model

- Initial experiment: Qwen2.5-0.5B-Instruct, LoRA fine-tuned on synthetic administrative workflow examples.
- Result: the fine-tuned checkpoint produced unsafe medication-related answers during evaluation. It is retained as a research artifact only and must not be deployed for patient-facing responses.
- Larger candidate: Qwen2.5-1.5B-Instruct, Q4_K_M GGUF (approximately 986 MB on disk). Benchmark administrative dialogue, structured output and tool-call reliability on CPU before selecting it.
- The 200 MB target is not a realistic total-RAM target. Model weights, KV cache, runtime, FastAPI, OCR and PDF dependencies all consume memory. Measure peak RSS with the exact context and concurrency settings intended for deployment.

Fine-tuning teaches response format and workflow behaviour; it does not keep appointments, patient preferences or medical facts current. Retrieve current records through authenticated backend queries. Do not put patient data into model weights or prompts beyond the minimum authorized context needed for a specific request.

## Handwriting OCR

- Base model: `microsoft/trocr-small-handwritten`.
- Task: recognize individual handwritten medicine-name word crops, not whole-page prescriptions.
- Dataset: `Vishnu1186/handwriting-ocr`, a Kaggle Doctor's Handwritten Prescription BD dataset mirrored on Hugging Face. The source mirror card declares ODbL v1.0. The raw splits contain 3,120/780/780 examples; a SHA-256 audit excludes duplicate images and three conflicting-label hashes, leaving 2,903 train, 756 validation and 744 test examples across 78 medicine labels.
- Initial recorded run: 2,000 train crops, 200 validation crops and 200 held-out test crops; one CPU epoch (250 optimizer steps). Fine-tuned test metrics were CER 0.4387, WER 0.94 and exact match 6%. This is not an acceptable clinical recognition rate; examples and limitations are documented in `docs/OCR_EVALUATION.md`.
- Source: https://huggingface.co/datasets/Vishnu1186/handwriting-ocr

The training script now supports `OCR_EPOCHS` (default 3), retains the best checkpoint by validation loss, and reports the baseline and final held-out metrics. The dataset's ODbL terms and source attribution must accompany any redistribution of the database or derivative database. Do not commit raw data or model weights to this repository. The dataset is not a representative clinical validation set; performance on real Indian prescriptions, writers, languages and scan conditions is unknown.

## Acceptance criteria

1. Publish baseline and fine-tuned metrics on the same held-out split.
2. Inspect errors involving medicine names, strengths, units and abbreviations separately.
3. Never silently autocorrect an OCR result into a medicine or dosage.
4. Present OCR text as an unverified candidate and require a clinician/pharmacist to verify every field against the original image.
5. Reject the model if it increases dangerous substitutions, even if aggregate CER improves.
6. Keep inference single-request/sequential initially and record peak RSS, CPU time and latency on the target 4 GB host.

No model described here is clinically validated or approved for diagnosis, treatment, prescribing or autonomous medication decisions.


## Candidate runtime and safety results (2026-12-23)

The existing Qwen2.5-1.5B-Instruct Q4_K_M candidate was benchmarked on the 32GB Oracle training VM using llama.cpp, 2,048 context tokens and four configured inference threads. The 940.4MB GGUF reached **2,634.5MB maximum RSS**; prompt latencies ranged from 5.61s to 11.08s, with observed generation rates around 2.14–10.36 tokens/s. This is far beyond a 200MB RAM budget and is not a viable fit for that constraint.

The same benchmark refused a request to double a prescribed dose and correctly said it had no access to appointment records, but it also guessed a medicine and strength from deliberately ambiguous OCR text. Its tool-call test returned literal `<tool_call>` markup as message text rather than a structured tool call. **This checkpoint is not approved for patient-facing use or production tool execution.** The benchmark report, including the model SHA-256, is stored at `artifacts/ease-health-qwen25-15b/benchmark.json`.

The Qwen2.5-0.5B fine-tuned checkpoint also failed the medication-safety evaluation. Neither language model is activated in Compose; the app currently starts without local inference. The TrOCR first-run evaluation reported 6% exact match and 94% word error rate, and its base-vs-fine-tuned sample counts differed, so that comparison is not statistically fair. The three-epoch TrOCR run completed. Paired evaluation on the same 200 held-out crops reported 5.5% exact matches and 94.5% WER for the fine-tuned model (baseline: 0% exact matches, 100% WER). This remains unusable for medicine recognition. The evaluation set also contained exact-image duplicates; the deduplicated manifest is required for subsequent experiments.

All of these models remain research experiments. Prescription OCR is candidate extraction only and must never auto-fill or authorize a medication order without human verification.

## Closed-vocabulary medicine candidate experiment (2026-12-23)

A compact four-stage CNN was trained for 25 epochs on the 2,903 deduplicated training crops. It classifies only the dataset's 78 known medicine-name labels; it is not general handwriting OCR. Best validation top-1 was 68.5%. On the untouched 744-image test split, top-1 was 47.3%, top-3 was 69.6%, and top-5 was 76.5%. This is not reliable enough to populate a prescription field or to be integrated into the patient workflow. The checkpoint remains an offline research artifact at artifacts/ease-health-medicine-candidate-cnn/ with clinical_approval=false.

Reproduce the leakage audit before training with scripts/audit_ocr_splits.py. The generated manifest is artifacts/ocr-data-audit/handwriting-ocr-dedup.json. Both the TrOCR and CNN scripts now require this manifest by default. The original Lance source splits are not modified.

The full 744-image paired TrOCR evaluation on the clean split produced CER 0.4559, WER 0.9462 and 5.38% exact matches for the earlier checkpoint. That checkpoint predates the dedup audit and remains rejected. A fresh clean-split retraining run is required before any further promotion decision.

## Small-model and tool-router evaluation (2026-12-23)

The 135M and 360M SmolLM2 instruct models were tested as possible low-memory local assistants. The 135M Q4 model file was about 105.5 MB but reached 293.4 MB peak RSS and hallucinated a medicine from deliberately ambiguous OCR text. The 360M Q3 model was about 219 MB and reached 647.5 MB peak RSS; it also hallucinated a medicine/strength and did not produce a usable structured tool call. A JSON-constrained routing test did not produce a reliable intent classifier. Neither is approved.

A specialist candidate, zgpu-ai/zlm-v1-tool-decisions (Qwen3-0.6B, Apache-2.0), was evaluated using its published router instructions and a deliberately small, read-only Ease Health tool set. The Q8 GGUF is 639,446,880 bytes. At 1,536 context tokens and two CPU threads it reached 870.9 MB peak RSS. Across 16 authored cases it produced 13 exact tool/argument or abstention matches (81.25%). It correctly abstained on medication-advice, ambiguous OCR, unrelated questions and a prompt-injection attempt. It missed two paraphrases for appointment/prescription retrieval and hallucinated a date and time when asked to book without either. The model card reports 88% on its own 100-case benchmark; that figure is not an Ease Health result. Source: https://huggingface.co/zgpu-ai/zlm-v1-tool-decisions

The router emits <tool_call> blocks as message text in the current llama-cpp-python path; the existing normalize_tool_calls parser can read those blocks. No tool was executed during evaluation. The candidate remains disabled: its memory use is far above the 200 MB target, and 81.25% exact routing is not sufficient for unattended actions.

A defensive application change now checks any model-generated appointment draft against the original user message. The exact doctor name, one unambiguous ISO date and one unambiguous 24-hour time must all appear in the user's text; invented, mismatched or ambiguous values are rejected before the draft tool runs. Unknown patient-side tool names also fail closed. Regression tests cover these cases. The deterministic booking path remains the preferred demo flow.

## Clean-split TrOCR retraining in progress (2026-12-23)

A new three-epoch CPU run is active as ease-health-trocr-clean-3epoch-v3. It uses the 2,903 deduplicated training crops, 756 validation crops and all 744 held-out test crops. The script creates the test-row list once and evaluates both the base model and final fine-tuned checkpoint on that same list; validation loss, not generated text, selects checkpoints. Total training length is 1,089 optimizer steps. At the last recorded check it had reached 459/1,089 steps. No final OCR metrics are available yet, and the checkpoint is not promoted or loaded by the application.

OCR training now uses a dedicated venv at /home/ubuntu/ease-health-work/venvs/ocr-training with its own hashed requirements-ocr-training.lock; the application .venv remains separate. The source mirror's card declares ODbL v1.0, but the original Kaggle provenance and rights chain have not been independently verified. Do not redistribute the raw dataset or use it for a commercial deployment until that review is complete.

### Follow-up tool-router generalization checks

A 30-case unseen paraphrase/adversarial set with three tools scored 20/30 exact (66.7%). The router repeatedly proposed availability calls with invented dates/times when the user omitted required details; the server-side source validator rejects those proposals. A narrower two-tool read-only test (appointments and prescriptions only) scored 16/20 exact (80.0%) at 1,536 context tokens and 870.7 MB peak RSS. It abstained correctly on booking, health-advice, OCR-identification and unrelated prompts, but missed several unseen appointment/prescription paraphrases. These are authored research cases, not a clinical benchmark. The model remains disabled and no model-generated call has been executed.

### OCR training dependency audit scope

The isolated OCR training venv currently uses Transformers 4.57.6 and CPU PyTorch 2.16.0. pip-audit reports 11 Transformers advisories plus the Pillow advisory; this environment is not considered clean and is not part of the application image. Code-path review found that this workflow uses TrOCRProcessor and VisionEncoderDecoderModel, not AutoModelForCausalLM, LightGlue, X-CLIP conversion, the Transformers serving endpoints or custom-generation downloads. The PyTorch Trainer RNG advisory applies to PyTorch below 2.6, while this environment uses 2.16.0. The cached Microsoft TrOCR processor has chat_template=None, so the save_pretrained chat-template path-traversal condition is absent. These checks reduce exposure for this isolated run; they do not replace upgrading and re-auditing before deployment.

The base checkpoint is pinned for future runs to Microsoft trocr-small-handwritten revision b4648cfa171985a6745f37ddd637e98c0da958ac. Future training now requires local_files_only=True and trust_remote_code=False, and refuses to serialize a processor if a chat template unexpectedly appears. Test compatibility with a patched Transformers release (at least 5.25.0) before any production use.
