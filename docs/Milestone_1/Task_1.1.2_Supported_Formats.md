# Subtask 1.1.2 – Supported Legal Document Types and Formats

## 1. Objective

Define the legal document types and file formats that LegalEase AI is intended to process.

## 2. Supported Legal Document Types

| Document Type | Purpose |
|---------------|---------|
| Employment Agreement | Identify employee obligations |
| NDA | Identify confidentiality conditions |
| Rental Agreement | Extract rental terms |
| Service Agreement | Identify service obligations |
| Business Contract | Analyze contractual conditions |
| MoU | Identify agreed responsibilities |
| Company Policy | Analyze organizational rules |

## 3. Proposed Supported File Formats

| Format | Processing Method |
|--------|-------------------|
| PDF | Text extraction |
| Scanned PDF | OCR processing |
| DOCX | Document text extraction |
| TXT | Plain text extraction |

## 4. Document Validation

- Verify the uploaded file format.
- Reject unsupported file types.
- Detect empty or corrupted files.
- Preserve page numbers where available.
- Protect confidential document information.

## 5. Processing Workflow

1. Upload the document.
2. Validate the file.
3. Extract text or perform OCR.
4. Divide text into meaningful chunks.
5. Generate embeddings.
6. Store vectors in the database.
7. Retrieve relevant document content.
8. Generate grounded answers with citations.

## 6. Expected Outcome

The system should process supported legal documents and provide accurate, source-grounded answers.

## 7. Conclusion

Defining supported document types and formats establishes the scope of LegalEase AI.