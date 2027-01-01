"""Starter airport lounge directory: 15 Indian airports, their departure lounges,
and which programme or bank lounge list names each lounge.

Compiled on 1 Jan 2027 from the official lists below. Each acceptance keeps the
lounge's line from its list as evidence. Airports' coordinates come from the
OurAirports open dataset (public domain). Arrival-only lounges are left out.
"""
from datetime import date

# Each list a lounge can appear on. A card is confirmed at a lounge when its rule's
# programme (`program`) or bank lounge set (`lounge_set`) matches one of these.
SOURCES = {
    "mc_india": {
        "program": "mastercard_in_domestic",
        "url": "https://www.utkarsh.bank.in/uploads/pdf/Mastercard_Lounge_List.pdf",
        "confidence": "official_unverified",
        "notes": "Mastercard India lounge programme list, as published by Utkarsh Bank (updated 29 Jan 2026). "
                 "Your bank's copy of the list may differ slightly.",
    },
    "visa_india": {
        "program": "visa_in_domestic",
        "url": "https://in.review.visa.com/content/dam/VCOM/regional/ap/india/global-elements/documents/"
               "in-participating-airport-lounges.pdf",
        "confidence": "official_unverified",
        "notes": "Visa India participating airport lounges list (undated).",
    },
    "hdfc_dcp": {
        "lounge_set": "hdfc_diners_privilege",
        "url": "https://v.hdfcbank.com/content/dam/hdfc-aem-microsites/diners-microsite/pdfs/DCI-Domestic-Lounges.pdf",
        "confidence": "official_unverified",
        "notes": "HDFC's lounge list for Diners Club Privilege (undated). It describes card-swipe entry; "
                 "HDFC moved this card to lounge vouchers from 1 Jul 2026, and voucher lounges may differ.",
    },
    "axis_set_a": {
        "lounge_set": "axis_set_a",
        "url": "https://www.axis.bank.in/docs/default-source/default-document-library/credit-cards/"
               "axis-bank-airport-lounge-access-program.pdf",
        "confidence": "official_unverified",
        "effective_from": date(2023, 6, 1),
        "notes": "Axis's lounge list for its 'Set A' cards. The document says the programme ran until "
                 "31 Aug 2025; Axis hasn't published a newer list we could read.",
    },
    "axis_set_b": {
        "lounge_set": "axis_set_b",
        "url": "https://www.axis.bank.in/docs/default-source/default-document-library/credit-cards/"
               "axis-bank-airport-lounge-access-program.pdf",
        "confidence": "official_unverified",
        "effective_from": date(2023, 6, 1),
        "notes": "Axis's lounge list for its 'Set B' cards. The document says the programme ran until "
                 "31 Aug 2025; Axis hasn't published a newer list we could read.",
    },
    "sbi_set_a": {
        "lounge_set": "sbi_set_a",
        "url": "https://www.sbicard.com/sbi-card-en/assets/docs/pdf/lounge-benefits.pdf",
        "confidence": "official_verified",
        "effective_from": date(2026, 1, 10),
        "notes": "SBI Card's domestic lounge list for its revised programme (w.e.f. 10 Jan 2026).",
    },
}

AIRPORTS = [
    # iata, name, city, lat, lng, search aliases
    ("DEL", "Indira Gandhi International Airport", "New Delhi", 28.55563, 77.09519, ["delhi", "new delhi", "igi"]),
    ("BOM", "Chhatrapati Shivaji Maharaj International Airport", "Mumbai", 19.0887, 72.8679, ["mumbai", "bombay", "csmia"]),
    ("BLR", "Kempegowda International Airport", "Bengaluru", 13.1979, 77.7063, ["bengaluru", "bangalore", "kempegowda"]),
    ("HYD", "Rajiv Gandhi International Airport", "Hyderabad", 17.23132, 78.42986, ["hyderabad", "rgia", "shamshabad"]),
    ("MAA", "Chennai International Airport", "Chennai", 12.99001, 80.1693, ["chennai", "madras"]),
    ("CCU", "Netaji Subhas Chandra Bose International Airport", "Kolkata", 22.65401, 88.44765, ["kolkata", "calcutta"]),
    ("AMD", "Sardar Vallabhbhai Patel International Airport", "Ahmedabad", 23.0772, 72.6347, ["ahmedabad"]),
    ("PNQ", "Pune International Airport", "Pune", 18.5821, 73.9197, ["pune", "lohegaon"]),
    ("GOI", "Goa International Airport (Dabolim)", "Goa", 15.38006, 73.83333, ["goa", "dabolim", "vasco"]),
    ("GOX", "Manohar International Airport (Mopa)", "Goa", 15.74426, 73.86062, ["goa", "mopa", "manohar", "pernem"]),
    ("COK", "Cochin International Airport", "Kochi", 10.15105, 76.40084, ["kochi", "cochin"]),
    ("JAI", "Jaipur International Airport", "Jaipur", 26.8242, 75.8122, ["jaipur"]),
    ("LKO", "Chaudhary Charan Singh International Airport", "Lucknow", 26.7606, 80.8893, ["lucknow"]),
    ("GAU", "Lokpriya Gopinath Bordoloi International Airport", "Guwahati", 26.10665, 91.58523, ["guwahati"]),
    ("IXC", "Shaheed Bhagat Singh International Airport", "Chandigarh", 30.6735, 76.7885, ["chandigarh", "mohali"]),
]

D, I = "domestic", "international"

# key, iata, terminal, side, name, operator, {source: the lounge's line in that list}
LOUNGES = [
    # --- Delhi ---------------------------------------------------------------------------------
    ("DEL-T1-D-encalm", "DEL", "T1", D, "Encalm Lounge", "Encalm", {
        "mc_india": "Encalm Lounge Domestic T1 Departure - Indira Gandhi International Airport, New Delhi, Terminal 1",
        "visa_india": "Encalm Lounge DEL01 Domestic Terminal 1",
        "axis_set_a": "New Delhi Encalm Lounge Domestic T1",
        "axis_set_b": "New Delhi Encalm Lounge Domestic T1",
        "sbi_set_a": "New Delhi Encalm Lounge Domestic T1",
    }),
    ("DEL-T2-D-encalm", "DEL", "T2", D, "Encalm Lounge", "Encalm", {
        "visa_india": "Encalm Lounge DEL02 Domestic T2",
        "hdfc_dcp": "Delhi New Delhi Encalm Lounge Domestic T2 Terminal 2",
        "axis_set_a": "New Delhi New Delhi Domestic T2 Lounge Domestic T2",
        "axis_set_b": "New Delhi New Delhi Domestic T2 Lounge Domestic T2",
    }),
    ("DEL-T3-D-encalm", "DEL", "T3", D, "Encalm Lounge", "Encalm", {
        "mc_india": "Encalm Lounge Domestic T3 Departure - Indira Gandhi International Airport, New Delhi, Terminal 3",
        "visa_india": "Encalm Lounge DEL03 Domestic Terminal 3",
        "hdfc_dcp": "Delhi New Delhi Encalm Lounge Domestic T3 Terminal 3",
        "axis_set_a": "New Delhi Encalm Lounge Domestic T3",
        "axis_set_b": "New Delhi Encalm Lounge Domestic T3",
        "sbi_set_a": "New Delhi Encalm Lounge Domestic T3",
    }),
    ("DEL-T3-I-encalm", "DEL", "T3", I, "Encalm Lounge", "Encalm", {
        "mc_india": "Encalm Lounge International T3 Departure - Indira Gandhi International Airport, New Delhi, Terminal 3",
        "visa_india": "Encalm Lounge DEL04 International Terminal 3",
        "hdfc_dcp": "Delhi New Delhi Encalm Lounge International T3 Terminal 3",
        "sbi_set_a": "New Delhi Encalm Lounge International T3",
    }),
    # --- Mumbai --------------------------------------------------------------------------------
    ("BOM-T1B-D-adani", "BOM", "T1B", D, "Adani Lounge", "Adani", {
        "mc_india": "Adani Lounge T1B Domestic Departure - Chhatrapati Shivaji International Airport, Mumbai, Terminal 1B",
        "visa_india": "Adani Lounge BOM02 Domestic Terminal 1B",
        "sbi_set_a": "Mumbai Adani Lounge Domestic T1B",
    }),
    ("BOM-T1B-D-oasis", "BOM", "T1B", D, "Oasis Lounge", None, {
        "hdfc_dcp": "Maharashtra Mumbai Oasis Domestic T1B Terminal 1B",
        "axis_set_b": "Mumbai Oasis Lounge Domestic T1B",
    }),
    ("BOM-T1B-D-goodtimes", "BOM", "T1B", D, "Good Times Bar", None, {
        "mc_india": "Good Times Bar T1B Domestic Departure - Chhatrapati Shivaji International Airport, Mumbai, Terminal 1B",
        "visa_india": "Good Times Bar BOM03 Domestic Terminal 1B",
    }),
    ("BOM-T1C-D-travelclub", "BOM", "T1C", D, "Travel Club Lounge", "Travel Club", {
        "mc_india": "Travel Club Lounge - Chhatrapati Shivaji International Airport, Mumbai, Terminal 1c Domestic Departure",
        "visa_india": "Travel Club BOM01 Domestic Terminal 1C",
        "axis_set_a": "Mumbai Travel Club Lounge Domestic T1c",
        "axis_set_b": "Mumbai Travel Club Lounge Domestic T1c",
    }),
    ("BOM-T2-D-adani", "BOM", "T2", D, "Adani Lounge", "Adani", {
        "mc_india": "Adani Lounge Domestic T2 Departure - Chhatrapati Shivaji International Airport, Mumbai, Terminal 2",
        "axis_set_a": "Mumbai Adani Lounge Domestic T2",
        "axis_set_b": "Mumbai Adani Lounge Domestic T2",
    }),
    ("BOM-T2-D-travelclub", "BOM", "T2", D, "Travel Club Lounge", "Travel Club", {
        "visa_india": "Travel Club BOM04 Domestic Terminal 2",
        "hdfc_dcp": "Maharashtra Mumbai Travel Club Lounge (MALS) Domestic T2 Terminal 2",
        "sbi_set_a": "Mumbai Travel Club Domestic T2",
    }),
    ("BOM-T2-I-adani-east", "BOM", "T2", I, "Adani East Lounge", "Adani", {
        "mc_india": "Adani East Lounge T2 International Departure - Chhatrapati Shivaji International Airport, Mumbai, Terminal 2",
        "sbi_set_a": "Mumbai Adani East Lounge International T2",
    }),
    ("BOM-T2-I-loyalty", "BOM", "T2", I, "Loyalty Lounge (Clipper)", None, {
        "hdfc_dcp": "Maharashtra Mumbai Loyalty Lounge (Clipper) International Terminal 2",
    }),
    # --- Bengaluru -----------------------------------------------------------------------------
    ("BLR-T1-D-blr", "BLR", "T1", D, "BLR Domestic Lounge", None, {
        "mc_india": "BLR Domestic T1 Departure - Kempegowda International Airport, Bengaluru, Terminal 1",
        "hdfc_dcp": "Karnataka Bangalore BLR Domestic Lounge Domestic Terminal 1",
        "axis_set_a": "Bangalore BLR Domestic Lounge Domestic T1",
        "axis_set_b": "Bangalore BLR Domestic Lounge Domestic T1",
    }),
    ("BLR-T1-D-080", "BLR", "T1", D, "080 Domestic Lounge", "080 Lounges", {
        "mc_india": "080 Domestic T1 Departure - Kempegowda International Airport, Bengaluru, Terminal 1",
        "visa_india": "080 Domestic Lounge - West PH 1 BLR101 / West PH 2 BLR102 / East BLR104 Domestic Terminal 1",
        "sbi_set_a": "Bangalore 080 Domestic Lounge - West PH 2 Domestic T1",
    }),
    ("BLR-T2-D-080", "BLR", "T2", D, "080 Domestic Lounge", "080 Lounges", {
        "mc_india": "080 Domestic T2 Departure - Kempegowda International Airport, Bengaluru, Terminal 2",
        "visa_india": "080 Domestic Lounge BLR9 Domestic Terminal 2",
        "hdfc_dcp": "Karnataka Bangalore 080 Domestic Lounge Domestic Terminal 2",
        "axis_set_a": "Bangalore 080 Domestic Lounge Domestic T2",
        "axis_set_b": "Bangalore 080 Domestic Lounge Domestic T2",
    }),
    ("BLR-T2-I-080", "BLR", "T2", I, "080 International Lounge", "080 Lounges", {
        "mc_india": "080 International T2 Departure - Kempegowda International Airport, Bengaluru, Terminal 2",
        "visa_india": "080 International Lounge BLR10 International Terminal 2",
        "sbi_set_a": "Bangalore 080 International Lounge International T2",
    }),
    # --- Hyderabad -----------------------------------------------------------------------------
    ("HYD-T1-D-encalm", "HYD", "T1", D, "Encalm Lounge", "Encalm", {
        "mc_india": "Encalm Lounge Domestic T1 Departure - Rajiv Gandhi International Airport, Hyderabad, Terminal 1",
        "visa_india": "Encalm Lounge HYD01 Domestic Terminal 1",
        "hdfc_dcp": "Telangana Hyderabad Encalm Lounge Domestic Terminal 1",
        "axis_set_a": "Hyderabad Encalm Lounge Domestic T1",
        "axis_set_b": "Hyderabad Encalm Lounge Domestic T1",
        "sbi_set_a": "Hyderabad Encalm Lounge Domestic T1",
    }),
    ("HYD-T1-I-encalm", "HYD", "T1", I, "Encalm Lounge", "Encalm", {
        "mc_india": "Encalm Lounge International T1 Departure - Rajiv Gandhi International Airport, Hyderabad, Terminal 1",
        "visa_india": "Encalm Lounge HYD02 International Terminal 1",
        "hdfc_dcp": "Telangana Hyderabad Encalm Lounge International Terminal 1",
        "sbi_set_a": "Hyderabad Encalm Lounge International T1",
    }),
    # --- Chennai -------------------------------------------------------------------------------
    ("MAA-T1-D-travelclub-a", "MAA", "T1", D, "Travel Club Lounge A", "Travel Club", {
        "mc_india": "Travel Club Lounge A Domestic T1 Departure - Chennai International Airport, Terminal 1",
        "visa_india": "Travel Club Lounge -T1 Lounge A MAA01 Domestic Terminal 1",
        "hdfc_dcp": "Tamil Nadu Chennai Travel Club Lounge A Domestic Terminal 1",
        "axis_set_a": "Chennai Travel Club Lounge A Domestic T1",
        "axis_set_b": "Chennai Travel Club Lounge A Domestic T1",
    }),
    ("MAA-T1-D-travelclub-b", "MAA", "T1", D, "Travel Club Lounge B", "Travel Club", {
        "mc_india": "Travel Club Lounge B Domestic T1 Departure - Chennai International Airport, Terminal 1",
        "visa_india": "Travel Club Lounge -T1 Lounge B MAA03 Domestic Terminal 1",
        "hdfc_dcp": "Tamil Nadu Chennai Travel Club Lounge B Domestic Terminal 1",
        "axis_set_a": "Chennai Travel Club Lounge B Domestic T1",
        "axis_set_b": "Chennai Travel Club Lounge B Domestic T1",
        "sbi_set_a": "Chennai Travel Club Lounge -T1 Lounge B Domestic T1",
    }),
    ("MAA-T4-D-travelclub", "MAA", "T4", D, "Travel Club Lounge", "Travel Club", {
        "mc_india": "Travel Club Lounge Domestic T4 Departure - Chennai International Airport, Terminal 4",
        "visa_india": "Travel Club Lounge - T4 Terminal MAA04 Domestic Terminal 4",
    }),
    ("MAA-T2-I-travelclub", "MAA", "T2", I, "Travel Club Lounge", "Travel Club", {
        "mc_india": "Travel Club Lounge International T2 Departure - Chennai International Airport, Terminal 2",
        "visa_india": "Travel Club Lounge - T2 Terminal MAA02 International",
        "hdfc_dcp": "Tamil Nadu Chennai Travel Club Lounge International Terminal 4",
        "sbi_set_a": "Chennai Travel Club Lounge - T2 Terminal International T2",
    }),
    # --- Kolkata -------------------------------------------------------------------------------
    ("CCU-T1-D-travelclub", "CCU", "T1", D, "Travel Club Lounge", "Travel Club", {
        "mc_india": "Travel Club Lounge Domestic T1 Departure - Netaji Subhash Chandra Bose International Airport, Kolkata, Terminal 1",
        "visa_india": "Travel Club Lounge Domestic CCU01 Domestic T1",
        "hdfc_dcp": "West Bengal Kolkata Travel Club Lounge Domestic Terminal 1",
        "axis_set_a": "Kolkata Travel Club Lounge Domestic T1",
        "axis_set_b": "Kolkata Travel Club Lounge Domestic T1",
        "sbi_set_a": "Kolkata Travel Club Lounge Domestic T1",
    }),
    ("CCU-T1-D-travelclub-annex", "CCU", "T1", D, "Travel Club Lounge Annex", "Travel Club", {
        "visa_india": "Travel Club Lounge Annex Domestic CCU03 Domestic T1",
    }),
    ("CCU-T2-I-travelclub", "CCU", "T2", I, "Travel Club Lounge", "Travel Club", {
        "mc_india": "Travel Club Lounge International T2 Departure - Netaji Subhash Chandra Bose International Airport, Kolkata, Terminal 2",
        "sbi_set_a": "Kolkata Travel Club Lounge International",
    }),
    # --- Ahmedabad -----------------------------------------------------------------------------
    ("AMD-T1-D-adani", "AMD", "T1", D, "The Lounge (Adani)", "Adani", {
        "mc_india": "The Lounge Domestic T1 Departure - Sardar Vallabhbhai Patel International Airport, Ahmedabad, Terminal 1",
        "visa_india": "Adani Lounge AMD01 Domestic Terminal 1",
        "hdfc_dcp": "Gujarat Ahmedabad The Lounge Domestic Terminal 1",
        "axis_set_b": "Ahmedabad The Lounge Domestic T1",
        "sbi_set_a": "Ahmedabad The Lounge Domestic T1",
    }),
    ("AMD-T2-D-adani", "AMD", "T2", D, "Adani Lounge", "Adani", {
        "visa_india": "Adani Lounge AMD04 Domestic Terminal 2",
    }),
    ("AMD-T2-I-adani", "AMD", "T2", I, "Adani Silver Lounge", "Adani", {
        "mc_india": "The Lounge International T2 Departure - Sardar Vallabhbhai Patel International Airport, Ahmedabad, Terminal 2",
        "visa_india": "Adani Silver Lounge-International AMD02 International Terminal 2",
    }),
    # --- Pune ----------------------------------------------------------------------------------
    ("PNQ-NEW-D-elysian", "PNQ", "New", D, "Elysian Lounge", "Elysian", {
        "mc_india": "Elysian Lounge FF Domestic Departure / Elysian Lounge GF Domestic Departure - Pune International Airport",
        "visa_india": "Elysian Lounge PNQ3 Domestic New Integrated Bldg",
        "sbi_set_a": "Pune Elysian Lounge Domestic Terminal",
    }),
    ("PNQ-NEW-I-elysian", "PNQ", "New", I, "Elysian Lounge", "Elysian", {
        "mc_india": "Elysian Lounge International Departure - Pune International Airport",
        "visa_india": "Elysian Lounge PNQ5 International New Integrated Terminal Bldg",
    }),
    ("PNQ-T1-D-earth", "PNQ", "T1", D, "Earth Lounge", "Earth", {
        "hdfc_dcp": "Maharashtra Pune Earth Domestic Terminal 1",
        "axis_set_b": "Pune Earth Lounge Domestic T1",
    }),
    # --- Goa -----------------------------------------------------------------------------------
    ("GOI-T1-D-travelclub", "GOI", "T1", D, "Travel Club Lounge", "Travel Club", {
        "mc_india": "Travel Club Lounge Domestic T1 Departure - Dabolim Airport",
        "visa_india": "Travel Club Lounge Domestic GOI01 Domestic Terminal 1",
    }),
    ("GOI-T1-I-travelclub", "GOI", "T1", I, "Travel Club Lounge", "Travel Club", {
        "mc_india": "Travel Club Lounge International T1 Departure - Dabolim Airport",
        "visa_india": "Travel Club Lounge International GOI02 International Terminal 1",
    }),
    ("GOI-T1-D-goodtimes", "GOI", "T1", D, "Good Times Lounge and Bar", None, {
        "axis_set_b": "Goa Good Times Lounge And Bar Domestic T1",
    }),
    ("GOX-T1-D-encalm", "GOX", "T1", D, "Encalm Lounge", "Encalm", {
        "mc_india": "Encalm Lounge Domestic T1 Departure - Manohar International Airport, Pernem, Terminal 1",
        "visa_india": "Encalm Lounge GOX02 Domestic Terminal 1",
    }),
    ("GOX-T1-I-encalm", "GOX", "T1", I, "Encalm Lounge", "Encalm", {
        "mc_india": "Encalm Lounge International T1 Departure - Manohar International Airport, Pernem, Terminal 1",
        "visa_india": "Encalm Lounge GOX01 International Terminal 1",
    }),
    # --- Kochi ---------------------------------------------------------------------------------
    ("COK-T1-D-earth", "COK", "T1", D, "Earth Lounge", "Earth", {
        "mc_india": "Earth Lounge Domestic T1 Departure - Cochin International Airport, Terminal 1",
        "hdfc_dcp": "Kerala Cochin Earth Domestic Terminal 1",
        "axis_set_b": "Kochi Earth Lounge Domestic T1",
    }),
    ("COK-T1-D-travelclub", "COK", "T1", D, "Travel Club Lounge", "Travel Club", {
        "visa_india": "Travel Club Lounge COK1 Domestic Terminal 1",
    }),
    ("COK-T3-I-earth", "COK", "T3", I, "Earth Lounge", "Earth", {
        "mc_india": "Earth Lounge International T3 Departure - Cochin International Airport, Terminal 3",
        "visa_india": "Earth Lounge COK2 International Terminal 3",
    }),
    # --- Jaipur --------------------------------------------------------------------------------
    ("JAI-T2-D-thelounge", "JAI", "T2", D, "The Lounge", None, {
        "mc_india": "The Lounge - Jaipur International Airport, Jaipur, Terminal 2 Domestic Departure",
        "visa_india": "The Lounge JAI01 Domestic Terminal 2",
    }),
    ("JAI-T1-D-primus", "JAI", "T1", D, "Primus Lounge", "Primus", {
        "axis_set_b": "Jaipur Primus Lounge Domestic T1",
    }),
    # --- Lucknow -------------------------------------------------------------------------------
    ("LKO-T3-D-cip", "LKO", "T3", D, "CIP Lounge", None, {
        "mc_india": "CIP Lounge - Chaudhary Charan Singh International Airport, Lucknow, Terminal 3 Domestic Departure",
    }),
    ("LKO-T3-D-adani", "LKO", "T3", D, "Adani Lounge", "Adani", {
        "visa_india": "Adani Lounge LKO01 Domestic Terminal 3",
    }),
    ("LKO-T3-I-budweiser", "LKO", "T3", I, "Budweiser Lounge", None, {
        "mc_india": "Budweiser - Chaudhary Charan Singh International Airport, Lucknow, Terminal 3 International Departure",
    }),
    ("LKO-T2-D-thelounge", "LKO", "T2", D, "The Lounge", None, {
        "axis_set_b": "Lucknow The Lounge Domestic T2",
    }),
    # --- Guwahati ------------------------------------------------------------------------------
    ("GAU-T1-D-thelounge", "GAU", "T1", D, "The Lounge", None, {
        "mc_india": "The Lounge - Lokpriya Gopinath Bordoloi International Airport, Guwahati, Terminal 1 Domestic Departure",
        "visa_india": "The Lounge GAU01 / GAU02 Domestic Terminal 1",
    }),
    # --- Chandigarh ----------------------------------------------------------------------------
    ("IXC-MAIN-D-primus", "IXC", "Main", D, "Primus Lounge", "Primus", {
        "mc_india": "Primus Lounge Domestic Departure - Chandigarh International Airport, Main Terminal",
        "visa_india": "Primus Lounge IXC6 Domestic",
    }),
    ("IXC-MAIN-I-primus", "IXC", "Main", I, "Primus Lounge", "Primus", {
        "mc_india": "Primus Lounge International Departure - Chandigarh International Airport, Main Terminal",
        "visa_india": "Primus Lounge IXC5 International",
    }),
    ("IXC-MAIN-D-crambar", "IXC", "Main", D, "The Cram Bar", None, {
        "axis_set_b": "Chandigarh The Cram Bar Domestic T1",
    }),
]
