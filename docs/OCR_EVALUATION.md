# Handwriting OCR experiment: current evaluation

## Status

Neither TrOCR nor the closed-vocabulary CNN is approved for patient-facing transcription or prescribing. OCR output must never silently populate or change a prescription.

## Dataset and leakage audit

The source is Vishnu1186/handwriting-ocr, a Lance conversion of the Kaggle Doctor's Handwritten Prescription BD dataset (not RxHandBD). The mirror card declares ODbL v1.0; the images remain subject to their original authors' rights. Preserve attribution and review database/content rights before redistribution.

SHA-256 auditing found exact-image duplicates across and within the original splits, including three identical images with conflicting medicine labels. The reproducible audit script excludes all duplicates and conflicting-label hashes while preserving test > validation > train priority. Clean split counts: 2,903 train, 756 validation, 744 test. The source tables are unchanged. The local directory is named training-data/doctor-prescription-bd.

## TrOCR results

The earlier three-epoch checkpoint was trained before deduplication (2,000 training crops) and therefore may have seen duplicate images that also appear in held-out splits. On the clean 744-image test set, paired baseline-vs-fine-tuned evaluation reported:

- Base TrOCR: CER 5.7331, WER 1.0000, exact match 0%.
- Fine-tuned checkpoint: CER 0.4559, WER 0.9462, exact match 5.38%.

The fine-tuned model often emits partial names (for example, Baclofen -> Bacfen and Tridosil -> Trisil). This is not acceptable for medicine recognition. The evaluation is paired but the checkpoint itself predates the clean-split audit, so it is not a final generalization claim.

## Closed-vocabulary candidate classifier

A compact CNN trained on the clean 2,903-image training split classifies only the dataset's 78 known medicine labels. On the clean 744-image test split: top-1 47.3%, top-3 69.6%, top-5 76.5%. It is not general OCR and is not reliable enough to integrate into the patient workflow.

## Safety gate

Do not infer strength, dosage, frequency, route, or duration. Any future candidate must be compared with the original image and explicitly confirmed by an authorized user. Unknown medicines outside the 78-label vocabulary must be treated as unrecognized.
