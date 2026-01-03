import os
import pickle
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

MODEL_PATH = 'spam_classifier.pkl'
VECTORIZER_PATH = 'tfidf_vectorizer.pkl'

# Example categories: 0=spam, 1=promotions, 2=important
CATEGORY_MAP = {0: 'spam', 1: 'promotions', 2: 'important'}

class SpamClassifier:
    def __init__(self):
        self.model = None
        self.vectorizer = None
        if os.path.exists(MODEL_PATH) and os.path.exists(VECTORIZER_PATH):
            with open(MODEL_PATH, 'rb') as f:
                self.model = pickle.load(f)
            with open(VECTORIZER_PATH, 'rb') as f:
                self.vectorizer = pickle.load(f)
        else:
            self.model = LogisticRegression(max_iter=1000)
            self.vectorizer = TfidfVectorizer()

    def train(self, texts, labels):
        X = self.vectorizer.fit_transform(texts)
        self.model.fit(X, labels)
        with open(MODEL_PATH, 'wb') as f:
            pickle.dump(self.model, f)
        with open(VECTORIZER_PATH, 'wb') as f:
            pickle.dump(self.vectorizer, f)

    def predict(self, subject, content):
        if not self.model or not self.vectorizer:
            return 'unknown'
        text = subject + ' ' + content
        X = self.vectorizer.transform([text])
        pred = self.model.predict(X)[0]
        return CATEGORY_MAP.get(pred, 'unknown')

# Example usage for training:
# classifier = SpamClassifier()
# texts = ["Win a prize now", "Your invoice attached", "Meeting agenda"]
# labels = [0, 1, 2]  # 0=spam, 1=promotions, 2=important
# classifier.train(texts, labels)
# print(classifier.predict("Win money", "Click here to claim"))
