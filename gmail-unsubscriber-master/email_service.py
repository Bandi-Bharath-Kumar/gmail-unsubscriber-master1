from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from enums import SCOPES
import os.path
import json

class EmailService:
    @staticmethod
    def get_service(email_provider='gmail'):
        if email_provider.lower() == 'gmail':
            return EmailService._get_gmail_service()
        elif email_provider.lower() == 'outlook':
            return EmailService._get_outlook_service()
        else:
            raise ValueError("Unsupported email provider. Only 'gmail' and 'outlook' are supported.")

    @staticmethod
    def _get_gmail_service(credentials_path=None):
        creds = None
        token_path = "token.json"
        
        # Get credentials path from environment variable or parameter
        if not credentials_path:
            credentials_path = os.environ.get('GMAIL_CREDENTIALS_PATH', 'credentials.json')
        
        # Check if token exists and is valid
        if os.path.exists(token_path):
            creds = Credentials.from_authorized_user_file(token_path, SCOPES.SCOPES.value)
            
        # If there are no valid credentials available, let the user log in
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(credentials_path):
                    raise FileNotFoundError(f"Credentials file not found at {credentials_path}. Please provide valid Gmail credentials JSON file.")
                flow = InstalledAppFlow.from_client_secrets_file(
                    credentials_path, SCOPES.SCOPES.value
                )
                creds = flow.run_local_server(port=0)
            # Save the credentials for the next run
            with open(token_path, "w") as token:
                token.write(creds.to_json())

        # Call the Gmail API
        return build("gmail", "v1", credentials=creds)

    @staticmethod
    def _get_outlook_service():
        # Check for app password in environment or configuration
        app_password = os.environ.get('OUTLOOK_APP_PASSWORD')
        if not app_password:
            # Try to load from a config file
            try:
                with open('outlook_config.json', 'r') as f:
                    config = json.load(f)
                    app_password = config.get('app_password')
            except (FileNotFoundError, json.JSONDecodeError, KeyError):
                raise ValueError("Outlook app password not found. Please set OUTLOOK_APP_PASSWORD environment variable or create outlook_config.json")
        
        # Here you would initialize and return your Outlook service
        # This is a placeholder - implement actual Outlook service connection
        return {"type": "outlook", "app_password": app_password}