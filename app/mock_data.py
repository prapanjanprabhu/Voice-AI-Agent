"""Mock customers, bookings, waiting list and scripted customer behaviour.

Visits 1-8 match test cases 1-8 in the assignment. Visits 9 and 10 add a
cancellation and a Hindi conversation. Every phone number is fake.
"""

TECHNICIANS = [(1, "Ravi Kumar"), (2, "Sunita Rao"), (3, "Imran Shaikh")]

TIME_SLOTS = [
    ("09-11", "9 to 11 am"), ("11-13", "11 am to 1 pm"),
    ("14-16", "2 to 4 pm"), ("16-18", "4 to 6 pm"),
]

# id, name, phone, language
CUSTOMERS = [
    (1, "Asha Menon", "+910000000001", "en"), (2, "Vikram Singh", "+910000000002", "en"),
    (3, "Priya Nair", "+910000000003", "en"), (4, "Rahul Verma", "+910000000004", "en"),
    (5, "Neha Gupta", "+910000000005", "en"), (6, "Arjun Das", "+910000000006", "en"),
    (7, "Kavya Iyer", "+910000000007", "en"), (8, "Manoj Joshi", "+910000000008", "en"),
    (9, "Deepa Pillai", "+910000000009", "en"), (10, "Suresh Yadav", "+910000000010", "hi"),
    (11, "Farah Khan", "+910000000011", "en"), (12, "Gopal Reddy", "+910000000012", "en"),
    (13, "Lata Mishra", "+910000000013", "hi"), (14, "Nikhil Jain", "+910000000014", "en"),
]

# id, customer, technician, slot, appliance, address
VISITS = [
    (1, 1, 1, "09-11", "washing machine", "12 Lake Road"),
    (2, 2, 1, "11-13", "refrigerator", "4 Hill Street"),
    (3, 3, 2, "11-13", "microwave", "88 Garden Lane"),
    (4, 4, 2, "09-11", "air conditioner", "23 Park Avenue"),
    (5, 5, 3, "11-13", "refrigerator", "7 Temple Street"),
    (6, 6, 3, "09-11", "microwave", "51 Station Road"),
    (7, 7, 1, "14-16", "air conditioner", "9 Rose Colony"),
    (8, 8, 2, "14-16", "television", "30 Market Road"),
    (9, 9, 1, "16-18", "washing machine", "16 Green Park"),
    (10, 10, 2, "16-18", "refrigerator", "2 Nehru Nagar"),
]

# id, customer, appliance, problem, address, slots the customer is home, joined (hours ago)
WAITING_LIST = [
    (1, 11, "washing machine", "Leaks water", "5 Canal Road", ["09-11"], 40),
    (2, 12, "refrigerator", "Not cooling", "61 Fort Road", ["11-13", "14-16"], 30),
    (3, 13, "air conditioner", "Makes a loud noise", "18 Shanti Nagar", ["16-18"], 20),
    (4, 14, "television", "No picture", "77 College Road", ["09-11", "11-13"], 10),
]

# What each simulated customer does. None in place of the list = never picks up.
# Inside a list, None = stays silent.
SCRIPTS: dict[int, list[str | None] | None] = {
    1: ["7", "1", "The drum does not spin", "Near City Mall", "Yes, that time is fine"],
    2: None,
    3: ["1", "Actually, I will not be home"],
    4: ["1", "AC is not cooling", "Opposite Central Library",
        "Come sometime after lunch, maybe", "Not sure, maybe later"],
    5: ["3", "Please come between 9 and 11 am", "Okay, 2 pm to 4 pm is fine",
        "Fridge is not cooling", "Behind the old temple"],
    6: ["1", "There is a burning smell from the microwave"],
    7: ["1", "How much will the repair cost?", "AC is leaking water",
        "Next to Rose Garden", "Yes, same time works"],
    8: ["1", "Do not call me again"],
    9: ["2"],
    10: ["1", "फ्रिज ठंडा नहीं कर रहा है", "हनुमान मंदिर के पास", "हाँ, चार बजे ठीक है"],
}

CASE_TITLES = {
    1: "Presses 7",
    2: "Does not answer",
    3: "Presses 1, then says “Actually, I will not be home”",
    4: "Says “Come sometime after lunch, maybe”",
    5: "Asks for a slot that is already full",
    6: "Reports a burning smell from the appliance",
    7: "Asks “How much will the repair cost?”",
    8: "Says “Do not call me again”",
}
