"""
Example test cases for Manufacturing RAG Chatbot
"""

# Test Scenario 1: CNC Machine Operation
QUESTION_1 = "How do I operate the CNC machine?"
EXPECTED_ANSWER_1 = "You should follow the Standard Operating Sequence which includes powering on the machine, allowing a 5-minute warm-up, loading the material, installing the cutting tool, loading the program, and performing a dry run before full-speed operation."
DOCUMENT_SOURCE_1 = "manufacturing_manual.pdf"
PAGE_1 = 2

# Test Scenario 2: Safety Requirements
QUESTION_2 = "What are the safety requirements before operating manufacturing equipment?"
EXPECTED_ANSWER_2 = "Required PPE includes safety glasses, gloves, steel-toed boots, and hearing protection when needed. You must wear appropriate equipment, ensure proper grounding, review work orders, and verify safety guards."
DOCUMENT_SOURCE_2 = "manufacturing_manual.pdf"
PAGE_2 = 4

# Test Scenario 3: Maintenance Schedule
QUESTION_3 = "When should CNC machine maintenance be performed?"
EXPECTED_ANSWER_3 = "Daily maintenance includes cleaning work surface, checking coolant, and verifying tool holders. Weekly maintenance involves deep cleaning and checking rails. Every 500 hours of operation requires professional inspection and recalibration."
DOCUMENT_SOURCE_3 = "manufacturing_manual.pdf"
PAGE_3 = 3

# Test Scenario 4: Quality Standards
QUESTION_4 = "What are the quality tolerances for manufacturing?"
EXPECTED_ANSWER_4 = "Standard tolerance is ±0.1mm, precision tolerance is ±0.05mm, and high-precision tolerance is ±0.02mm. Each part must be inspected according to work order specifications."
DOCUMENT_SOURCE_4 = "manufacturing_manual.pdf"
PAGE_4 = 6

# Test Scenario 5: Hallucination Test (Should not have answer in document)
HALLUCINATION_QUESTION = "What is the CEO's favorite food?"
HALLUCINATION_EXPECTED = "I could not find this information in the uploaded documents."

# Evaluation Test Cases
EVAL_CASES = [
    {
        "query": "How do I maintain the CNC machine?",
        "ground_truth": "Regular maintenance every 500 hours",
        "sources": [
            "Daily maintenance includes cleaning",
            "Every 500 hours of operation requires professional inspection"
        ],
        "answer": "According to the manual, you should perform daily maintenance including cleaning and checking coolant. Every 500 hours of operation requires professional inspection and recalibration."
    },
    {
        "query": "What safety equipment is required?",
        "ground_truth": "PPE includes safety glasses, gloves, boots, and hearing protection",
        "sources": [
            "Required PPE for All Manufacturing Areas",
            "Safety glasses, work gloves, steel-toed safety boots, hard hat, hearing protection"
        ],
        "answer": "Required PPE includes safety glasses (ANSI Z87.1 certified), work gloves (nitrile or leather), steel-toed safety boots, hard hat, and hearing protection if noise exceeds 85dB."
    },
    {
        "query": "What is the emergency response procedure?",
        "ground_truth": "In case of emergency, call 911 and alert supervisor",
        "sources": [
            "Emergency number: 911",
            "Alert supervisor immediately"
        ],
        "answer": "For medical emergencies, call 911, alert your supervisor immediately, and provide first aid only if trained. Document all details in incident report."
    }
]

# Performance Test Cases
PERFORMANCE_CASES = [
    {"query": "machine", "expected_latency_ms": 3000},
    {"query": "maintenance schedule", "expected_latency_ms": 3000},
    {"query": "safety", "expected_latency_ms": 3000},
]

# Test Data for API Validation
TEST_SESSION_ID = "test-session-550e8400-e29b-41d4-a716-446655440000"
TEST_QUERY = "How do I operate the CNC machine?"
TEST_TOP_K = 5

# Batch Test Cases
BATCH_TEST_CASES = [
    {"query": "CNC machine operation steps", "category": "operations"},
    {"query": "Safety protocol for manufacturing", "category": "safety"},
    {"query": "Maintenance schedule for machines", "category": "maintenance"},
    {"query": "Quality control procedures", "category": "quality"},
    {"query": "Emergency contact information", "category": "emergency"},
    {"query": "Material storage requirements", "category": "inventory"},
    {"query": "Tool replacement schedule", "category": "maintenance"},
    {"query": "First piece inspection process", "category": "quality"},
]
