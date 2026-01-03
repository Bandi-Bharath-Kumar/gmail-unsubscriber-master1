from spam_classifier import SpamClassifier

# Example training data (add more real samples for better results)
texts = [
    "Win a prize now", "Congratulations, you won!", "Limited time offer",  # spam
    "Your invoice attached", "Payment received", "Account statement",      # banking
    "Class schedule update", "Exam results", "Assignment due",             # education
    "Project meeting", "Team update", "HR policy change"                   # work
]
labels = [
    0, 0, 0,  # spam
    1, 1, 1,  # banking/promotions (choose 1 for promotions, 2 for important/work, etc.)
    2, 2, 2,  # education
    2, 2, 2   # work/important
]

classifier = SpamClassifier()
classifier.train(texts, labels)
print("Spam classifier trained and saved.")