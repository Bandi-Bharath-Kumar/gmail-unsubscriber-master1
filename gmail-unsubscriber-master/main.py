import selenium.common
from webdriver_manager.chrome import ChromeDriverManager
from google_auth_oauthlib.flow import InstalledAppFlow
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.errors import HttpError
from googleapiclient.discovery import build
from alive_progress import alive_bar
from selenium import webdriver
from datetime import datetime
from logger import Logger
from enums import SCOPES
from spam_classifier import SpamClassifier
import traceback
import os.path
import json
import csv

STATS_LOG_FILE = 'stats_log.csv'


CATEGORY_KEYWORDS = {
    'Promotions': ['sale', 'offer', 'discount', 'deal', 'promo', 'unsubscribe', 'newsletter'],
    'Banking': ['bank', 'account', 'statement', 'transaction', 'payment', 'credit', 'debit', 'loan'],
    'Education': ['university', 'college', 'course', 'class', 'exam', 'assignment', 'student', 'school'],
    'Work': ['meeting', 'project', 'deadline', 'work', 'office', 'hr', 'manager', 'team']
}
CATEGORY_DOMAINS = {
    'Promotions': ['@amazon', '@flipkart', '@ebay', '@offers', '@promo'],
    'Banking': ['@bank', '@hdfcbank', '@icicibank', '@sbi', '@axisbank'],
    'Education': ['@edu', '@university', '@college', '@school'],
    'Work': ['@company', '@work', '@office']
}


def categorize_email(subject, sender):
    subject = subject.lower()
    sender = sender.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in subject for kw in keywords):
            return category
    for category, domains in CATEGORY_DOMAINS.items():
        if any(domain in sender for domain in domains):
            return category
    return 'Other'


from email_service import EmailService

class GmailService:
    @staticmethod
    def get_service():
        try:
            # Get the appropriate email service based on environment variable or config
            email_provider = os.environ.get('EMAIL_PROVIDER', 'gmail').lower()
            service = EmailService.get_service(email_provider)
            return service
        except HttpError as error:
            Logger.write_to_log(traceback.format_exc())
        except Exception as e:
            Logger.write_to_log(f"Error initializing email service: {str(e)}\n{traceback.format_exc()}")


class MailFetcher:
    @staticmethod
    def get_mail_ids(service, user_id, search_string):
        import os
        max_results = int(os.environ.get('GMAIL_MAX_RESULTS', 50))
        try:
            print('[Gathering mail IDs please wait]')
            search_id = service.users().messages().list(userId=user_id,
                                                        q=search_string, labelIds=['INBOX'],
                                                        maxResults=max_results).execute()

            if search_id['resultSizeEstimate'] > 0:
                MailFetcher.id_gatherer(search_id)

                if 'nextPageToken' in search_id:
                    next_page_token = search_id['nextPageToken']

                    with alive_bar() as bar:
                        while True:
                            try:
                                search_id = service.users().messages().list(userId=user_id, q=search_string,
                                                                            labelIds=['INBOX'], maxResults=max_results,
                                                                            pageToken=next_page_token).execute()

                                MailFetcher.id_gatherer(search_id)

                                if 'nextPageToken' in search_id:
                                    next_page_token = search_id['nextPageToken']
                                else:
                                    print('[Finished Searching for mails]')
                                    break

                            except HttpError as error:
                                Logger.write_to_log(traceback.format_exc())
                        bar()

            else:
                print('Found 0 mails')
                Logger.write_to_log('Found 0 mails')

        except HttpError as error:
            Logger.write_to_log(traceback.format_exc())

    @staticmethod
    def id_gatherer(search_id):
        global final_list

        try:
            for ids in search_id['messages']:
                final_list.append(ids['id'])

        except KeyError as error:
            Logger.write_to_log(traceback.format_exc())

    @staticmethod
    def get_excluded_mails():  # Parses all the mails inside exclude.txt and returns a dictionary
        excluded_mails = {}
        try:
            with open('exclude.txt', 'r') as f:
                lines = f.readlines()
                s1 = slice(0, -1)
                for line in range(len(lines) - 1):
                    excluded_mails[lines[line][s1]] = True

                excluded_mails[lines[-1]] = True

            return excluded_mails

        except IndexError as error:
            excluded_mails['noValue'] = True
            Logger.write_to_log('exclude.txt is empty \n')
            return excluded_mails


def load_exclude_rules():
    try:
        with open('exclude_rules.json', 'r') as f:
            return json.load(f)
    except Exception:
        return {"domains": [], "senders": [], "keywords": []}


def is_excluded(message, exclude_rules):
    # Extract sender, subject, and snippet
    sender = ''
    subject = ''
    snippet = message.get('snippet', '').lower()
    for header in message.get('payload', {}).get('headers', []):
        if header['name'].lower() == 'from':
            sender = header['value'].lower()
        if header['name'].lower() == 'subject':
            subject = header['value'].lower()
    # Check domains
    for domain in exclude_rules.get('domains', []):
        if domain.lower() in sender:
            return True
    # Check senders
    for s in exclude_rules.get('senders', []):
        if s.lower() in sender:
            return True
    # Check keywords in sender, subject, or snippet
    for kw in exclude_rules.get('keywords', []):
        if kw.lower() in sender or kw.lower() in subject or kw.lower() in snippet:
            return True
    return False


def log_stats(total_scanned, unsubscribed, skipped, spam_detected):
    file_exists = os.path.isfile(STATS_LOG_FILE)
    with open(STATS_LOG_FILE, 'a', newline='') as csvfile:
        fieldnames = ['timestamp', 'total_scanned', 'unsubscribed', 'skipped', 'spam_detected']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            'timestamp': datetime.now().isoformat(),
            'total_scanned': total_scanned,
            'unsubscribed': unsubscribed,
            'skipped': skipped,
            'spam_detected': spam_detected
        })


class MailArchiver:
    @staticmethod
    def mark_as_archived(service, mail_ids):
        print(f'[Archiving {len(mail_ids)} mails]')

        options = Options()
        options.add_argument("--headless")
        options.add_argument("--log-level=3")
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

        sender_address = ''
        excluded_mails = MailFetcher.get_excluded_mails()
        exclude_rules = load_exclude_rules()
        unsubscribed = 0
        skipped = 0
        spam_detected = 0
        total_scanned = len(mail_ids)
        classifier = SpamClassifier()
        with alive_bar(len(mail_ids)) as bar:
            for i in range(len(mail_ids)):
                message = service.users().messages().get(userId='me', id=mail_ids[i], format='full').execute()
                current_labels = message['labelIds']

                # Extract sender for legacy exclusion
                for j in range(len(message['payload']['headers'])):
                    header_dict = message['payload']['headers'][j]
                    if header_dict['name'] == 'From':
                        sender_address = header_dict['value'].split('<')
                        if len(sender_address) > 1:
                            sender_address = sender_address[1][0:-1]
                        else:
                            sender_address = sender_address[0][0:-1]
                        Logger.write_to_log(f'in {i} From: {header_dict["value"]} \n')
                        break

                # Extract subject and snippet for classification
                subject = ''
                for header in message.get('payload', {}).get('headers', []):
                    if header['name'].lower() == 'subject':
                        subject = header['value']
                        break
                snippet = message.get('snippet', '')
                classification = classifier.predict(subject, snippet)
                Logger.write_to_log(f'Classification: {classification}\n')
                if classification == 'spam':
                    spam_detected += 1

                # Advanced exclusion
                if sender_address not in excluded_mails and not is_excluded(message, exclude_rules):
                    unsubscribed += 1
                    for j in range(len(message['payload']['headers'])):
                        header_dict = message['payload']['headers'][j]
                        if header_dict['name'] == 'List-Unsubscribe':
                            unsubscribe_link = header_dict['value'].split(',')
                            if len(unsubscribe_link) > 1:
                                unsubscribe_link[0] = unsubscribe_link[0][1:-1]
                                unsubscribe_link[1] = unsubscribe_link[1][2:-1]
                                for k in unsubscribe_link:
                                    if k.startswith('http'):
                                        Logger.write_to_log(f'in {i}: {k} \n')
                                        try:
                                            driver.get(k)
                                        except selenium.common.WebDriverException as error:
                                            Logger.write_to_log(f'Unable to load {unsubscribe_link[0]} \n')
                            else:
                                unsubscribe_link[0] = unsubscribe_link[0][1:-1]
                                if unsubscribe_link[0].startswith('http'):
                                    Logger.write_to_log(f'in {i}: {unsubscribe_link[0]} \n')
                                    try:
                                        driver.get(unsubscribe_link[0])
                                    except selenium.common.WebDriverException as error:
                                        Logger.write_to_log(f'Unable to load {unsubscribe_link[0]} \n')
                            break
                else:
                    skipped += 1
                    Logger.write_to_log(f'[Excluded]: {sender_address} (advanced rules) \n')

                Logger.write_to_log('-' * 20 + '\n')
                modified_labels = {
                    'removeLabelIds': current_labels}
                service.users().messages().modify(userId='me', id=mail_ids[i], body=modified_labels).execute()
                bar()
        log_stats(total_scanned, unsubscribed, skipped, spam_detected)


if __name__ == '__main__':
    import os
    import argparse
    
    # Set up argument parser
    parser = argparse.ArgumentParser(description='Gmail Unsubscriber')
    parser.add_argument('--credentials', 
                      help='Path to Gmail credentials JSON file',
                      default='credentials.json')
    parser.add_argument('--search-query', 
                      help='Search query for emails',
                      default='Unsubscribe')
    args = parser.parse_args()

    # Set environment variable for credentials path
    os.environ['GMAIL_CREDENTIALS_PATH'] = args.credentials

    Logger.create_log()  # Remove this line if you don't want logging

    final_list = []
    # Use command line argument for search query if provided
    search_query = args.search_query
    
    # Initialize the service with the provided credentials
    service = GmailService.get_service()
    if service:
        MailFetcher.get_mail_ids(service, 'me', search_query)
        MailArchiver.mark_as_archived(service, final_list)
    else:
        print("Failed to initialize Gmail service. Check your credentials.")
    
    Logger.close_log()
