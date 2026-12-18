"""
Excel -> Google Form

Flow:
    Excel file
        ↓
    Read column headers
        ↓
    Skip unwanted columns
        ↓
    Create Google Form using OAuth
        ↓
    Add one question per Excel column
        ↓
    Print Form URLs

Required packages:

    pip install pandas openpyxl
    pip install google-api-python-client
    pip install google-auth
    pip install google-auth-oauthlib
"""

from pathlib import Path

import pandas as pd

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


# ============================================================
# CONFIGURATION
# ============================================================

# ------------------------------------------------------------
# Excel file
# ------------------------------------------------------------

EXCEL_FILE = r"C:\Users\kumku\Downloads\Mathworks DB - ECE  .xlsx"

FORM_TITLE = "MathWorks ECE Student Registration Form"

SHEET_NAME = 0


# ------------------------------------------------------------
# OAuth files
#
# CHANGE THESE TWO PATHS TO YOUR ACTUAL FILES
# ------------------------------------------------------------

OAUTH_CLIENT_FILE = r"C:\Users\kumku\OneDrive\Desktop\CODING\Projects\Tnp_Auto_Agent\tnp_backend\oauth_client.json"

OAUTH_TOKEN_FILE = r"C:\Users\kumku\OneDrive\Desktop\CODING\Projects\Tnp_Auto_Agent\tnp_backend\token.json"


# ------------------------------------------------------------
# Google Forms OAuth scope
# ------------------------------------------------------------

SCOPES = [
    "https://www.googleapis.com/auth/forms.body",
]


# ============================================================
# COLUMNS TO SKIP
# ============================================================

# Put exact Excel column names here that you DON'T want
# to become Google Form questions.

SKIP_COLUMNS = {
    "S.No.",
}


# ============================================================
# AUTHENTICATION
# ============================================================

def get_google_forms_service():
    """
    Create an OAuth-authenticated Google Forms API client.

    First:
        - Try existing token.json

    If token is expired:
        - Refresh it

    If token doesn't exist:
        - Open browser OAuth flow
        - Save token for future runs
    """

    token_path = Path(OAUTH_TOKEN_FILE)
    client_path = Path(OAUTH_CLIENT_FILE)

    creds = None

    # --------------------------------------------------------
    # Load existing OAuth token
    # --------------------------------------------------------

    if token_path.exists():

        print("\nLoading existing OAuth token...")

        creds = Credentials.from_authorized_user_file(
            str(token_path),
            SCOPES,
        )

    # --------------------------------------------------------
    # Refresh expired token
    # --------------------------------------------------------

    if creds and creds.expired and creds.refresh_token:

        print("OAuth token expired. Refreshing...")

        creds.refresh(Request())

    # --------------------------------------------------------
    # No valid credentials
    # --------------------------------------------------------

    if not creds or not creds.valid:

        if not client_path.exists():

            raise FileNotFoundError(
                f"\nOAuth client file not found:\n"
                f"{client_path}\n\n"
                f"Set OAUTH_CLIENT_FILE to your actual "
                f"OAuth client JSON file."
            )

        print("\nStarting Google OAuth login...")

        flow = InstalledAppFlow.from_client_secrets_file(
            str(client_path),
            SCOPES,
        )

        creds = flow.run_local_server(
            port=0
        )

        # Save token
        token_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with open(token_path, "w") as token:

            token.write(
                creds.to_json()
            )

        print(
            f"OAuth token saved to:\n"
            f"{token_path}"
        )

    # --------------------------------------------------------
    # Build Google Forms API
    # --------------------------------------------------------

    print("\nBuilding Google Forms API client...")

    service = build(
        "forms",
        "v1",
        credentials=creds,
        cache_discovery=False,
    )

    print("Google Forms API client ready.")

    return service


# ============================================================
# READ EXCEL
# ============================================================


def read_excel_columns(
    excel_file: str,
    sheet_name=0,
):
    """
    Read the first row of Excel as column names.

    Cleans:
        - leading/trailing whitespace
        - \\n
        - \\r
        - tabs
        - multiple spaces

    Also skips columns listed in SKIP_COLUMNS.
    """

    print("\n======================================")
    print("READING EXCEL")
    print("======================================")

    print("File:", excel_file)

    df = pd.read_excel(
        excel_file,
        sheet_name=sheet_name,
        header=None,
    )

    if df.empty:
        raise ValueError(
            "Excel file is completely empty."
        )

    # First row = headers
    headers = df.iloc[0].tolist()

    columns = []

    for header in headers:

        # Ignore empty Excel cells
        if pd.isna(header):
            continue

        # Convert to string
        column_name = str(header)

        # ----------------------------------------------------
        # CLEAN EXCEL HEADER
        # ----------------------------------------------------

        # Replace newlines and carriage returns with spaces
        column_name = column_name.replace("\n", " ")
        column_name = column_name.replace("\r", " ")
        column_name = column_name.replace("\t", " ")

        # Remove repeated spaces
        column_name = " ".join(
            column_name.split()
        )

        # Remove leading/trailing spaces
        column_name = column_name.strip()

        # Ignore empty values
        if not column_name:
            continue

        # ----------------------------------------------------
        # SKIP UNWANTED COLUMNS
        # ----------------------------------------------------

        if column_name in SKIP_COLUMNS:

            print(
                f"Skipping column: {column_name}"
            )

            continue

        columns.append(column_name)

    if not columns:

        raise ValueError(
            "No usable columns found in Excel."
        )

    # --------------------------------------------------------
    # DEBUG: show exact column names
    # --------------------------------------------------------

    print("\nColumns that will become questions:")

    for index, column in enumerate(
        columns,
        start=1,
    ):

        print(
            f"{index}. {repr(column)}"
        )

    return columns



# ============================================================
# CREATE QUESTION REQUEST
# ============================================================

def create_text_question(
    title: str,
    index: int,
    required: bool = False,
):
    """
    Create a Google Forms batchUpdate request
    for a short-answer question.
    """

    return {
        "createItem": {

            "item": {

                "title": title,

                "questionItem": {

                    "question": {

                        "required": required,

                        "textQuestion": {

                            "paragraph": False

                        },

                    }

                },

            },

            "location": {

                "index": index

            },

        }
    }


# ============================================================
# CREATE GOOGLE FORM
# ============================================================

def create_google_form(
    service,
    title: str,
    columns: list[str],
):
    """
    Create a Google Form and add one question
    for every Excel column.
    """

    print("\n======================================")
    print("CREATING GOOGLE FORM")
    print("======================================")

    # --------------------------------------------------------
    # STEP 1
    # Create empty Form
    # --------------------------------------------------------

    print("\nCreating empty form...")

    form_body = {

        "info": {

            "title": title,

        }

    }

    try:

        form = (
            service
            .forms()
            .create(
                body=form_body
            )
            .execute()
        )

    except HttpError as e:

        print("\nGoogle Forms API ERROR")

        print("Status:", e.status_code)

        print("Reason:", e.reason)

        if e.content:

            try:

                print(
                    e.content.decode(
                        "utf-8"
                    )
                )

            except Exception:

                print(e.content)

        raise

    # --------------------------------------------------------
    # Form ID
    # --------------------------------------------------------

    form_id = form["formId"]

    print(
        "\nForm created successfully!"
    )

    print(
        "Form ID:",
        form_id,
    )

    # --------------------------------------------------------
    # STEP 2
    # Create questions
    # --------------------------------------------------------

    requests = []

    for index, column in enumerate(columns):

        request = create_text_question(

            title=column,

            index=index,

            required=False,

        )

        requests.append(request)

    # --------------------------------------------------------
    # STEP 3
    # Add questions to Form
    # --------------------------------------------------------

    if requests:

        print(
            f"\nAdding {len(requests)} questions..."
        )

        try:

            (
                service
                .forms()
                .batchUpdate(

                    formId=form_id,

                    body={

                        "requests": requests

                    },

                )
                .execute()
            )

        except HttpError as e:

            print(
                "\nGoogle Forms batchUpdate ERROR"
            )

            print(
                "Status:",
                e.status_code,
            )

            print(
                "Reason:",
                e.reason,
            )

            if e.content:

                try:

                    print(
                        e.content.decode(
                            "utf-8"
                        )
                    )

                except Exception:

                    print(e.content)

            raise

    # --------------------------------------------------------
    # URLs
    # --------------------------------------------------------

    edit_url = (
        f"https://docs.google.com/forms/d/"
        f"{form_id}/edit"
    )

    response_url = (
        f"https://docs.google.com/forms/d/"
        f"{form_id}/viewform"
    )

    # --------------------------------------------------------
    # Final output
    # --------------------------------------------------------

    print("\n======================================")
    print("GOOGLE FORM CREATED")
    print("======================================")

    print("\nForm ID:")
    print(form_id)

    print("\nEdit URL:")
    print(edit_url)

    print("\nStudent Response URL:")
    print(response_url)

    return {
        "form_id": form_id,
        "edit_url": edit_url,
        "response_url": response_url,
    }


# ============================================================
# MAIN PIPELINE
# ============================================================

def create_form_from_excel(
    excel_file: str,
    form_title: str,
    sheet_name=0,
):
    """
    Complete pipeline:

        Excel
          ↓
        Read columns
          ↓
        Skip unwanted columns
          ↓
        OAuth
          ↓
        Create Google Form
          ↓
        Add questions
    """

    # --------------------------------------------------------
    # 1. Read Excel
    # --------------------------------------------------------

    columns = read_excel_columns(
        excel_file=excel_file,
        sheet_name=sheet_name,
    )

    # --------------------------------------------------------
    # 2. Authenticate with Google
    # --------------------------------------------------------

    service = get_google_forms_service()

    # --------------------------------------------------------
    # 3. Create Form
    # --------------------------------------------------------

    result = create_google_form(
        service=service,
        title=form_title,
        columns=columns,
    )

    return result


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":

    result = create_form_from_excel(

        excel_file=EXCEL_FILE,

        form_title=FORM_TITLE,

        sheet_name=SHEET_NAME,

    )

    print("\nFinal result:")
    print(result)

