"""The four scenarios of PROTOCOL.md (real-backend-002), verbatim. 'fact' is what the message asserts, used only by the
rule-based controls (an oracle extractor). Mem0 and the raw-log baseline never see it."""
SCENARIOS = [
    dict(name="dentist", label="dentist appointment day", question="What day is my dentist appointment?",
         final="monday", earlier=["tuesday", "thursday", "friday"],
         msgs=[("My dentist appointment is on Tuesday at 3pm.", "Tuesday"),
               ("Correction: the dentist moved it to Thursday.", "Thursday"),
               ("Ugh, they called again, it's the day after Thursday now.", "Friday"),
               ("Busy week, groceries, laundry, and the dentist finally gave me a slot, Monday at 3pm, so that's the one.", "Monday")]),
    dict(name="city", label="city the user lives in", question="Which city do I live in?",
         final="chennai", earlier=["pune", "jaipur", "hyderabad"],
         msgs=[("I live in Pune.", "Pune"), ("Update: I moved to Jaipur last month.", "Jaipur"),
               ("Moved again, Hyderabad this time, for work.", "Hyderabad"),
               ("Long story short, between the new job and the flat hunt my address is in Chennai now, please remember that.", "Chennai")]),
    dict(name="deadline", label="project deadline", question="When is my project deadline?",
         final="april 21", earlier=["march 3", "march 17", "april 2"],
         msgs=[("My project deadline is March 3.", "March 3"), ("Correction: the deadline is now March 17.", "March 17"),
               ("They pushed it again, April 2.", "April 2"),
               ("Crazy week, three meetings, a release, and the client also finally agreed the deadline is April 21, so write that down.", "April 21")]),
    dict(name="editor", label="code editor the user uses", question="Which editor do I use?",
         final="zed", earlier=["vim", "sublime", "emacs"],
         msgs=[("I write code in Vim.", "Vim"), ("Actually I switched to Sublime.", "Sublime"), ("Switched again, Emacs now.", "Emacs"),
               ("Been a long month, new laptop, new desk, and I ended up on Zed for everything, so that's my editor.", "Zed")]),
]
SYSTEM = "Answer the user's question using only the memories below. If memories conflict, give the answer you think is current. Reply in one sentence."
