# ClassSync — AI Smart Attendance System

## Run the app

From the project folder, start the API server and the camera/web app in separate PowerShell windows:

```powershell
python app/server.py
```

```powershell
python app/main.py
```

The first run prompts for the main administrator account. Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Camera scanning and recognition work without signing in; attendance management requires a teacher PIN.

## Access and registration

- **Teacher access:** select **Attendance** and enter the teacher's 4-digit PIN. The server checks the PIN and protects attendance and roster APIs.
- **Add a student:** choose **Add New Student** from the dashboard or Attendance page. Enter the student's name and roll number, add class, section, and other student details where they apply, capture the face using the live preview, then authorize with a teacher PIN or the main administrator email and password.
- **Remove a student:** choose **Remove**, confirm the deletion, and authorize with a teacher PIN or administrator credentials. The student's attendance rows and face embedding are deleted with the student record.
- **Register and manage teachers:** sign in as the main administrator and open **Teachers** or choose **Add teacher**. Registration collects the teacher's full name, email, phone, subject, and unique 4-digit PIN; the main administrator email and password authorize the registration. The directory lets administrators update contact details, subject, and reset a teacher PIN.
- **Administrator settings:** sign in as the main administrator and select **Settings**.

Teacher PINs and administrator passwords are stored as salted hashes. Teacher PINs must be unique. The camera-to-API attendance and embedding routes also require a local service credential stored in the SQLite database; credentials and face embeddings are never written to the application log.

## Logging

The app and API write timestamped logs under `resources/logs/`. Logs record startup and shutdown, API status and timing, authentication outcomes, registration and removal actions, attendance updates, camera errors, and recognition changes. They do not record student names or roll numbers, passwords, PINs, or face embeddings.

## Build Windows executables

Activate the project virtual environment, then run:

```bat
compile.bat -build-exe
```

This creates `app\server.exe` and `app\app.exe`.

## Run workflow tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use temporary SQLite databases and stub camera scans, so they do not need a physical camera or change the project's registration database.
