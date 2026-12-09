"""Curated educational clinical reference topics supplementing MedlinePlus and MedMCQA."""

from __future__ import annotations

from typing import Any


def get_clinical_reference_docs() -> list[dict[str, Any]]:
    """
    Return structured plain-language educational reference documents for foundational
    healthcare topics (anatomy, physiology, common tests, medication classes, terminology,
    biology, and first aid) that complement MedlinePlus XML and MedMCQA.
    """
    raw_topics: list[dict[str, Any]] = [
        {
            "doc_id": "ref_human_heart_function",
            "title": "How the Human Heart Works",
            "also_called": ["Human heart function", "Cardiac circulation", "Heart chambers and valves", "How the heart works"],
            "groups": ["Anatomy and Physiology", "Blood, Heart and Circulation"],
            "sections": [
                {
                    "heading": "How the heart pumps blood",
                    "body": (
                        "The heart is a muscular organ about the size of a closed fist that pumps blood continuously through two connected loops: "
                        "the pulmonary circuit (to the lungs) and the systemic circuit (to the rest of the body). "
                        "It has four chambers—two upper atria (right and left) that receive blood, and two lower ventricles (right and left) that pump blood out."
                    ),
                    "bullets": [
                        "Right side of the heart: Oxygen-poor blood returning from the body enters the right atrium, passes through the tricuspid valve into the right ventricle, and is pumped through the pulmonary artery to the lungs to pick up oxygen and release carbon dioxide.",
                        "Left side of the heart: Oxygen-rich blood returns from the lungs to the left atrium, flows through the mitral valve into the thick-walled left ventricle, and is pumped through the aortic valve and aorta to nourish organs and tissues.",
                        "One-way valves (tricuspid, pulmonary, mitral, and aortic) prevent blood from flowing backward between beats.",
                        "Electrical conduction system: The sinoatrial (SA) node acts as the heart's natural pacemaker, sending electrical signals that coordinate atrial and ventricular contraction with each heartbeat.",
                    ],
                },
                {
                    "heading": "When to seek medical evaluation",
                    "body": "Seek prompt medical care for unexplained chest pain, shortness of breath, fainting, palpitations, or persistent swelling in the legs.",
                    "bullets": [],
                },
            ],
        },
        {
            "doc_id": "ref_kidney_function",
            "title": "How the Kidneys Work",
            "also_called": ["Kidney function", "Function of the kidneys", "Renal physiology", "Kidneys"],
            "groups": ["Anatomy and Physiology", "Kidneys and Urinary System"],
            "sections": [
                {
                    "heading": "Main functions of the kidneys",
                    "body": (
                        "The kidneys are two bean-shaped organs located near the middle of the back, one on each side of the spine. "
                        "Each kidney contains about a million tiny filtering units called nephrons that filter blood continuously to remove waste and maintain body balance."
                    ),
                    "bullets": [
                        "Waste and toxin removal: Filter urea, creatinine, and metabolic byproducts from the blood to form urine.",
                        "Fluid and electrolyte balance: Regulate sodium, potassium, calcium, phosphate, and water levels in the bloodstream.",
                        "Blood pressure control: Release the enzyme renin and adjust fluid volume to help keep blood pressure steady.",
                        "Red blood cell and bone support: Produce erythropoietin (stimulating red blood cell production) and activate vitamin D for healthy bones.",
                    ],
                },
            ],
        },
        {
            "doc_id": "ref_insulin_physiology",
            "title": "How Insulin Works in the Body",
            "also_called": ["Insulin function", "How insulin works", "Insulin and blood glucose"],
            "groups": ["Anatomy and Physiology", "Endocrine System"],
            "sections": [
                {
                    "heading": "Role of insulin in blood sugar regulation",
                    "body": (
                        "Insulin is a hormone made by beta cells in the pancreas. When you eat carbohydrates, glucose enters the bloodstream and blood sugar rises. "
                        "The pancreas releases insulin to act like a key that unlocks body cells—especially muscle, fat, and liver cells—so glucose can enter and be used for energy."
                    ),
                    "bullets": [
                        "Lowers blood glucose after meals by moving sugar from the blood into cells.",
                        "Signals the liver to store extra glucose as glycogen for later energy needs.",
                        "In type 1 diabetes, the immune system destroys insulin-producing cells so the body makes little or no insulin; in type 2 diabetes, cells become resistant to insulin's signal.",
                    ],
                },
            ],
        },
        {
            "doc_id": "ref_ecg_test",
            "title": "Electrocardiogram (ECG or EKG)",
            "also_called": ["ECG", "EKG", "ECG test", "Electrocardiography"],
            "groups": ["Diagnostic Tests and Screenings", "Blood, Heart and Circulation"],
            "sections": [
                {
                    "heading": "What is an ECG test and why is it done?",
                    "body": (
                        "An electrocardiogram (ECG or EKG) is a quick, painless, non-invasive test that records the electrical signals produced by the heart each time it beats. "
                        "Small adhesive sensors (electrodes) are placed on the chest, arms, and legs to trace heart rhythm and electrical conduction."
                    ),
                    "bullets": [
                        "Detects abnormal heart rhythms (arrhythmias) such as tachycardia, bradycardia, or atrial fibrillation.",
                        "Helps evaluate chest pain, shortness of breath, dizziness, or suspected heart attack (ischemia or injury).",
                        "Checks how well pacemakers, heart medications, or electrolyte balances are affecting cardiac conduction.",
                    ],
                },
            ],
        },
        {
            "doc_id": "ref_tachycardia_bradycardia",
            "title": "Tachycardia and Bradycardia (Heart Rate Terminology)",
            "also_called": ["Tachycardia", "Bradycardia", "Fast heart rate", "Slow heart rate"],
            "groups": ["Medical Terminology", "Blood, Heart and Circulation"],
            "sections": [
                {
                    "heading": "What is tachycardia?",
                    "body": (
                        "Tachycardia is a medical term for a heart rate that is faster than normal at rest—typically above 100 beats per minute in adults. "
                        "It can be a normal response to exercise, stress, fever, or caffeine, or it can result from medical conditions such as anemia, dehydration, thyroid overactivity, or cardiac arrhythmias."
                    ),
                    "bullets": [
                        "Sinus tachycardia: A steady fast rhythm triggered by physiological stress, fever, dehydration, or pain.",
                        "Arrhythmic tachycardia (such as SVT, atrial fibrillation, or ventricular tachycardia): Abnormal electrical signaling inside the heart that may cause palpitations, dizziness, or shortness of breath.",
                        "By contrast, bradycardia refers to an unusually slow resting heart rate (typically below 60 beats per minute in adults), which can be normal in well-trained athletes or caused by conduction blocks or medications.",
                    ],
                },
            ],
        },
        {
            "doc_id": "ref_paracetamol_acetaminophen",
            "title": "Paracetamol (Acetaminophen)",
            "also_called": ["Paracetamol", "Acetaminophen"],
            "groups": ["Drug Therapy", "Pain Relievers"],
            "sections": [
                {
                    "heading": "General uses and how it works",
                    "body": (
                        "Paracetamol (known as acetaminophen in the United States) is a widely used over-the-counter analgesic (pain reliever) and antipyretic (fever reducer). "
                        "It acts mainly in the central nervous system to reduce pain signaling and regulate body temperature, and unlike NSAIDs it has minimal anti-inflammatory effect in peripheral tissues."
                    ),
                    "bullets": [
                        "Commonly used for mild-to-moderate headache, muscle aches, toothache, fever, and osteoarthritis discomfort.",
                        "Generally gentler on the stomach lining than NSAIDs such as ibuprofen.",
                    ],
                },
                {
                    "heading": "Common side effects and safety considerations",
                    "body": "At standard therapeutic use, paracetamol is usually well tolerated with few stomach side effects. However, taking too much or combining multiple products containing paracetamol can cause serious liver injury.",
                    "bullets": [
                        "Rare allergic reactions (rash or swelling) or mild nausea.",
                        "Liver toxicity risk increases with excessive amounts, underlying liver disease, or heavy alcohol use—always check medication labels and consult a healthcare professional or pharmacist.",
                    ],
                },
            ],
        },
        {
            "doc_id": "ref_ibuprofen_nsaid",
            "title": "Ibuprofen (NSAID Pain Reliever)",
            "also_called": ["Ibuprofen", "NSAID", "Nonsteroidal anti-inflammatory drug"],
            "groups": ["Drug Therapy", "Pain Relievers"],
            "sections": [
                {
                    "heading": "General uses and how it works",
                    "body": (
                        "Ibuprofen is a nonsteroidal anti-inflammatory drug (NSAID) that reduces pain, fever, and inflammation by blocking cyclooxygenase (COX) enzymes that produce prostaglandins. "
                        "Unlike paracetamol (acetaminophen), ibuprofen actively targets swelling and tissue inflammation."
                    ),
                    "bullets": [
                        "Commonly used for inflammatory pain (sprains, arthritis, dental pain), menstrual cramps, headaches, and fever.",
                    ],
                },
                {
                    "heading": "Common side effects and safety considerations",
                    "body": "Because NSAIDs reduce protective prostaglandins in the stomach and affect kidney blood flow, common side effects involve the digestive tract.",
                    "bullets": [
                        "Stomach upset, heartburn, nausea, or abdominal discomfort (often reduced by taking with food).",
                        "Higher or prolonged use can increase the risk of stomach ulcers, gastrointestinal bleeding, kidney strain, or elevated blood pressure—consult a clinician before use if you have kidney, stomach, or heart conditions, or during pregnancy.",
                    ],
                },
            ],
        },
        {
            "doc_id": "ref_metformin",
            "title": "Metformin (Diabetes Medication)",
            "also_called": ["Metformin", "Biguanide"],
            "groups": ["Drug Therapy", "Diabetes Mellitus"],
            "sections": [
                {
                    "heading": "What metformin is used for",
                    "body": (
                        "Metformin is a widely prescribed oral medication (in the biguanide class) used primarily as a first-line treatment for type 2 diabetes, and sometimes for prediabetes or polycystic ovary syndrome (PCOS). "
                        "It lowers blood glucose by reducing the amount of sugar released by the liver and helping body cells respond better to insulin."
                    ),
                    "bullets": [
                        "Does not typically cause severe low blood sugar (hypoglycemia) when used alone.",
                        "Helps improve insulin sensitivity alongside healthy eating and physical activity.",
                    ],
                },
                {
                    "heading": "Common side effects and precautions",
                    "body": "Most side effects occur when starting the medication and often improve over time or when taken with meals.",
                    "bullets": [
                        "Common gastrointestinal side effects: nausea, upset stomach, bloating, gas, or diarrhea.",
                        "Long-term use can lower vitamin B12 levels in some people.",
                        "Very rarely, it is associated with lactic acidosis, particularly in severe kidney, liver, or heart impairment—review kidney function and dosing changes only with a prescribing clinician.",
                    ],
                },
            ],
        },
        {
            "doc_id": "ref_dna_genetics",
            "title": "DNA, Genes, and Genetic Diseases",
            "also_called": ["DNA", "Deoxyribonucleic acid", "Genes and genetic diseases"],
            "groups": ["Medical Science and Biology", "Genetics"],
            "sections": [
                {
                    "heading": "What DNA is and how it relates to genetic diseases",
                    "body": (
                        "DNA (deoxyribonucleic acid) is the molecule inside nearly every cell of the body that carries hereditary biological instructions. "
                        "Specific segments of DNA, called genes, tell cells how to build proteins needed for growth, metabolism, and normal body function."
                    ),
                    "bullets": [
                        "Changes or variants (mutations) in a gene's DNA sequence can alter how a protein works or stop it from being made properly.",
                        "Single-gene (monogenic) disorders, such as cystic fibrosis or sickle cell disease, result from variants in one specific gene inherited from parents.",
                        "Multifactorial conditions, such as type 2 diabetes and heart disease, involve combinations of many genetic variants interacting with lifestyle and environmental factors.",
                    ],
                },
            ],
        },
        {
            "doc_id": "ref_minor_burn_first_aid",
            "title": "First Aid for Minor Burns",
            "also_called": ["Minor burn first aid", "Treat a minor burn", "Burn first aid"],
            "groups": ["First Aid and Injuries"],
            "sections": [
                {
                    "heading": "Immediate first aid steps for a minor superficial burn",
                    "body": (
                        "For small, superficial (first-degree or minor second-degree) thermal burns, prompt gentle cooling helps limit tissue damage and ease pain."
                    ),
                    "bullets": [
                        "Cool the burn: Hold the area under cool (not ice-cold) running tap water for 10 to 20 minutes, or apply a clean cool wet compress.",
                        "Remove tight items gently: Take off rings, watches, or tight clothing near the burn before swelling starts, unless stuck to the skin.",
                        "Protect the skin: Loosely cover with a clean, sterile, non-stick bandage or dressing. Leave blisters intact to prevent infection.",
                        "What to avoid: Do NOT apply ice directly, butter, cooking oil, toothpaste, or greasy ointments, as these can trap heat or increase infection risk.",
                    ],
                },
                {
                    "heading": "When to seek emergency medical care",
                    "body": (
                        "Seek urgent medical attention if the burn is deep (white, charred, or leathery), larger than about 3 inches, involves the face, hands, feet, groin, or major joints, or was caused by chemicals or electricity."
                    ),
                    "bullets": [],
                },
            ],
        },
    ]

    docs: list[dict[str, Any]] = []
    for item in raw_topics:
        full_parts: list[str] = [item["title"]]
        also = item.get("also_called") or []
        if also:
            full_parts.append(" ".join(also))
        for sec in item["sections"]:
            body = (sec.get("body") or "").strip()
            bullets = sec.get("bullets") or []
            sec_lines = []
            if body:
                sec_lines.append(body)
            for b in bullets:
                sec_lines.append(f"- {b}")
            sec["text"] = "\n".join(sec_lines).strip()
            full_parts.append(sec["heading"])
            full_parts.append(sec["text"])
        full_text = "\n".join(full_parts).strip()
        summary = item["sections"][0]["body"][:600]
        docs.append(
            {
                "doc_id": item["doc_id"],
                "title": item["title"],
                "source": "ConfiRoute Clinical Reference (Educational)",
                "url": "",
                "subject": "General",
                "fingerprint": "",
                "text": full_text,
                "summary": summary,
                "also_called": also,
                "groups": item.get("groups", []),
                "sections": item["sections"],
            }
        )
    return docs
