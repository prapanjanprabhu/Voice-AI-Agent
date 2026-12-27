"""Everything the agent says, in English and Hindi."""
SLOT_LABELS = {
    "en": {"09-11": "9 to 11 am", "11-13": "11 am to 1 pm", "14-16": "2 to 4 pm", "16-18": "4 to 6 pm"},
    "hi": {"09-11": "सुबह 9 से 11 बजे", "11-13": "11 से 1 बजे", "14-16": "दोपहर 2 से 4 बजे", "16-18": "शाम 4 से 6 बजे"},
}

TEXT = {
    "en": {
        "greeting": "Hello {name}, this is the appliance repair service about your {appliance} visit tomorrow, {slot}.",
        "menu": "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule.",
        "wrong_key": "Sorry, that is not one of the options.",
        "silent": "Sorry, I did not hear anything.",
        "choice_confirm": "Thank you. I have a few short questions so the technician comes prepared.",
        "choice_cancel": "Your visit is cancelled. There is no charge. Thank you for telling us.",
        "choice_reschedule": "No problem, let us find another time.",
        "ask_problem": "What is the problem with your {appliance}?",
        "ask_landmark": "What is a landmark near your address?",
        "ask_slot_booked": "Your visit is booked for {slot}. Does that time suit you?",
        "ask_slot_new": "What time tomorrow suits you? Free times are: {options}.",
        "ask_slot_choose": "I need one exact time. Please choose one: {options}.",
        "slot_full": "Sorry, {slot} is already full.",
        "slot_moved": "Done, I have reserved {slot} for you.",
        "not_home": "Thank you for telling me. We will not send anyone at {slot}.",
        "faq_unknown": "I do not have that information, so I will not guess. A colleague will answer you.",
        "bye_scheduled": "Your visit is confirmed for tomorrow, {slot}. Goodbye.",
        "handoff": "I am passing this to a colleague, who will contact you soon. Goodbye.",
        "handoff_urgent": "Please switch the appliance off, unplug it if that is safe, and do not use it. "
                          "If there is smoke or fire, leave the area and call 112. "
                          "I am alerting a colleague right now.",
        "opted_out": "Understood. We will not call you again. Sorry for the trouble.",
    },
    "hi": {
        "greeting": "नमस्ते {name}, हम उपकरण मरम्मत सेवा से बोल रहे हैं। कल {slot} आपकी विज़िट बुक है।",
        "menu": "कल की विज़िट पक्की करने के लिए 1, रद्द करने के लिए 2, समय बदलने के लिए 3 दबाएँ।",
        "wrong_key": "माफ़ कीजिए, यह विकल्प सही नहीं है।",
        "silent": "माफ़ कीजिए, मुझे कुछ सुनाई नहीं दिया।",
        "choice_confirm": "धन्यवाद। तकनीशियन की तैयारी के लिए कुछ छोटे सवाल हैं।",
        "choice_cancel": "आपकी विज़िट रद्द कर दी गई है। कोई शुल्क नहीं है। बताने के लिए धन्यवाद।",
        "choice_reschedule": "कोई बात नहीं, दूसरा समय देखते हैं।",
        "ask_problem": "आपके उपकरण में क्या समस्या है?",
        "ask_landmark": "आपके पते के पास कोई पहचान की जगह बताइए।",
        "ask_slot_booked": "आपकी विज़िट {slot} बुक है। क्या यह समय ठीक है?",
        "ask_slot_new": "कल कौन सा समय ठीक रहेगा? खाली समय: {options}।",
        "ask_slot_choose": "मुझे एक पक्का समय चाहिए। कृपया इनमें से एक चुनिए: {options}।",
        "slot_full": "माफ़ कीजिए, {slot} का समय भर चुका है।",
        "slot_moved": "ठीक है, आपके लिए {slot} का समय रख दिया है।",
        "not_home": "बताने के लिए धन्यवाद। हम {slot} किसी को नहीं भेजेंगे।",
        "faq_unknown": "मेरे पास यह जानकारी नहीं है, इसलिए मैं अंदाज़ा नहीं लगाऊँगा। हमारे सहयोगी आपको बताएँगे।",
        "bye_scheduled": "आपकी विज़िट कल {slot} पक्की है। नमस्ते।",
        "handoff": "मैं यह बात हमारे सहयोगी को दे रहा हूँ, वे जल्द आपसे संपर्क करेंगे। नमस्ते।",
        "handoff_urgent": "कृपया उपकरण तुरंत बंद करें, सुरक्षित हो तो प्लग निकालें और इस्तेमाल न करें। "
                          "धुआँ या आग हो तो वहाँ से हटें और 112 पर कॉल करें। मैं अभी सहयोगी को सूचना दे रहा हूँ।",
        "opted_out": "ठीक है। हम आपको दोबारा कॉल नहीं करेंगे। असुविधा के लिए क्षमा करें।",
    },
}


def message(key: str, language: str, *, slot: str | None = None, options: list[str] | None = None, **values) -> str:
    labels = SLOT_LABELS[language]
    if slot:
        values["slot"] = labels[slot]
    if options is not None:
        values["options"] = ", ".join(labels[option] for option in options)
    return TEXT[language][key].format(**values)
