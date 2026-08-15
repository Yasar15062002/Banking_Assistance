"""
Generates a realistic Enterprise Banking Policy PDF for RAG testing.
"""
from pathlib import Path


def create_minimal_pdf(output_path: Path) -> None:
    """
    Creates a multi-page valid PDF with banking policy sections.
    """
    pages_text = [
        (
            "ENTERPRISE RETAIL BANKING POLICY - SECTION 1: PERSONAL LOANS\n\n"
            "1.1 Maximum Personal Loan Amount\n"
            "The maximum personal loan amount available to salaried employees is $100,000.\n"
            "For self-employed professionals, the maximum personal loan limit is capped at $75,000.\n\n"
            "1.2 Interest Rates & Tenure\n"
            "Standard personal loan interest rates start at 7.99% per annum fixed for prime customers (credit score >= 750).\n"
            "The minimum loan tenure is 12 months, and the maximum loan repayment tenure is 60 months.\n\n"
            "1.3 Eligibility Criteria\n"
            "Applicants must be at least 21 years old and not exceed 60 years at the time of loan maturity.\n"
            "A minimum monthly net income of $3,500 is required for salaried applicants."
        ),
        (
            "ENTERPRISE RETAIL BANKING POLICY - SECTION 2: MORTGAGES & HOME LOANS\n\n"
            "2.1 Maximum Home Loan Limit\n"
            "The maximum loan-to-value (LTV) ratio permitted is 80% for primary residential properties.\n"
            "The maximum loan ceiling for residential home purchases is $1,500,000.\n\n"
            "2.2 Repayment & Prepayment Terms\n"
            "Home loan tenures are offered up to a maximum duration of 30 years.\n"
            "No prepayment penalty applies to floating rate home loans for individual borrowers.\n"
            "Fixed-rate home loans are subject to an early settlement charge of 1.5% if redeemed within the first 3 years."
        ),
        (
            "ENTERPRISE RETAIL BANKING POLICY - SECTION 3: CREDIT CARDS & DAILY LIMITS\n\n"
            "3.1 Daily ATM Cash Withdrawal Limits\n"
            "Standard Tier Debit Card: $1,000 per calendar day.\n"
            "Platinum Tier Debit Card: $3,000 per calendar day.\n"
            "Signature & Infinite Tier Debit Cards: $5,000 per calendar day.\n\n"
            "3.2 Foreign Currency Transaction Fees\n"
            "All international card transactions incur a foreign exchange conversion markup fee of 2.0%.\n"
            "Emergency card replacement abroad carries a flat administrative surcharge of $50."
        ),
    ]

    objects = []
    
    # 1: Catalog
    # 2: Pages
    # For each page: Page object + Content stream object
    # Font object

    page_obj_ids = []
    content_obj_ids = []

    # Object 1: Catalog
    # Object 2: Pages parent
    # Object 3: Font
    font_id = 3

    curr_id = 4
    for _ in pages_text:
        page_obj_ids.append(curr_id)
        content_obj_ids.append(curr_id + 1)
        curr_id += 2

    # Build objects
    # Obj 1: Catalog
    objects.append("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    # Obj 2: Pages
    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(pages_text)} >>\nendobj\n"
    )

    # Obj 3: Font
    objects.append(
        "3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n"
    )

    # Pages and Streams
    for idx, text in enumerate(pages_text):
        p_id = page_obj_ids[idx]
        c_id = content_obj_ids[idx]

        # Escape special characters for PDF text stream
        escaped_lines = []
        for line in text.split("\n"):
            clean_l = (
                line.replace("\\", "\\\\")
                .replace("(", "\\(")
                .replace(")", "\\)")
            )
            escaped_lines.append(clean_l)

        # Build stream text layout
        stream_cmds = ["BT", "/F1 11 Tf", "50 750 Td", "14 TL"]
        for line in escaped_lines:
            if not line:
                stream_cmds.append("T*")
            else:
                stream_cmds.append(f"({line}) Tj")
                stream_cmds.append("T*")
        stream_cmds.append("ET")

        stream_body = "\n".join(stream_cmds)
        stream_bytes = stream_body.encode("latin1")

        # Page Object
        objects.append(
            f"{p_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {c_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>\n"
            f"endobj\n"
        )

        # Content Stream Object
        objects.append(
            f"{c_id} 0 obj\n"
            f"<< /Length {len(stream_bytes)} >>\n"
            f"stream\n{stream_body}\nendstream\n"
            f"endobj\n"
        )

    # Assemble complete PDF file
    header = "%PDF-1.4\n"
    body = "".join(objects)
    
    # Calculate xref
    xref_offsets = [0]
    current_offset = len(header.encode("latin1"))

    for obj in objects:
        xref_offsets.append(current_offset)
        current_offset += len(obj.encode("latin1"))

    total_objs = len(xref_offsets)

    xref_str = f"xref\n0 {total_objs}\n0000000000 65535 f \n"
    for offset in xref_offsets[1:]:
        xref_str += f"{offset:010d} 00000 n \n"

    trailer = (
        f"trailer\n"
        f"<< /Size {total_objs} /Root 1 0 R >>\n"
        f"startxref\n"
        f"{current_offset}\n"
        f"%%EOF\n"
    )

    full_pdf_content = (header + body + xref_str + trailer).encode("latin1")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(full_pdf_content)
    print(f"Generated banking policy sample PDF: {output_path} ({len(full_pdf_content)} bytes)")


if __name__ == "__main__":
    target_path = Path(__file__).resolve().parent / "pdf" / "retail_banking_policy.pdf"
    create_minimal_pdf(target_path)
