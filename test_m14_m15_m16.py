
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE_URL = "http://127.0.0.1:8000"

def post_request(endpoint, payload):
    url = BASE_URL + endpoint

    data = json.dumps(payload).encode("utf-8")

    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urlopen(request) as response:
            return json.loads(response.read().decode("utf-8"))

    except HTTPError as error:
        print(f"\nERROR at {endpoint}: HTTP {error.code}")
        print(error.read().decode("utf-8"))
        raise


# --------------------------------------------------
# M14: GRAPH & EVIDENCE RETRIEVAL
# --------------------------------------------------

question = "What investigations are recommended for atrial fibrillation?"

print("\nRunning M14: Evidence Retrieval...")

m14_response = post_request(
    "/qa/retrieve-evidence",
    {
        "question": question,
        "top_k": 10
    }
)

print("M14 completed.")
print("Evidence count:", m14_response.get("evidence_count"))


# --------------------------------------------------
# M15: EVIDENCE-GROUNDED ANSWER GENERATION
# --------------------------------------------------

print("\nRunning M15: Answer Generation...")

m15_response = post_request(
    "/qa/generate-answer",
    {
        "retrieval_result": m14_response,
        "max_evidence": 5
    }
)

print("M15 completed.")
print("Generation status:", m15_response.get("generation_status"))


# --------------------------------------------------
# M16: CITATION & ANSWER VALIDATION
# --------------------------------------------------

print("\nRunning M16: Citation Validation...")

m16_response = post_request(
    "/qa/validate-answer",
    {
        "retrieval_result": m14_response,
        "answer_result": m15_response
    }
)

print("\n========== M16 VALIDATION RESULT ==========")

print(json.dumps(m16_response, indent=4))

print("\nValidation status:", m16_response.get("validation_status"))
print("Is valid:", m16_response.get("is_valid"))
print("Citation coverage:", m16_response.get("citation_coverage"))
print("Evidence match count:", m16_response.get("evidence_match_count"))
print("Citation count:", m16_response.get("citation_count"))

print("\n========== PIPELINE COMPLETED ==========")
