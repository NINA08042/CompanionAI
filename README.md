````md
# CompanionAI

This README is intended for the following scenario:

- You already have the project code archive  
- You already have a ready-to-use `backend/.env` file  

You only need to follow the steps below.

---

## 1. Extract the Project

Unzip the archive to your local machine and enter the project directory.

---

## 2. Place the `.env` File

Put the provided `.env` file into:

```bash
backend/.env
````

If the file already exists, simply overwrite it.

---

## 3. Install Required Software

Make sure your computer has the following installed:

* Python 3.11
* Node.js and npm
* MongoDB

---

## 4. Start MongoDB

If MongoDB is already installed locally, start it first.

If you use Docker, run:

```bash
docker run -d --name companionai-mongo -p 27017:27017 mongo:7
```

---

## 5. Open Terminal and Enter Project Directory

For example:

```bash
cd /your/project/path/CompanionAI
```

---

## 6. Create Python Environment and Install Dependencies

```bash
python3.11 -m venv .backend-run-venv
source .backend-run-venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```

---

## 7. Install Frontend Dependencies

```bash
cd frontend/live2d-widget
npm install
cd ../..
```

---

## 8. Start the Project

Run in terminal:

```bash
./scripts/start_local.sh
```

If you are using macOS, you can also double-click:

* `启动助手.command`

---

## 9. Open in Browser

After successful startup, visit:

```
http://127.0.0.1:5001/
```

---

## Common Issues

### “backend/.env not found”

The `.env` file is not in the correct location.
Make sure the path is:

```bash
backend/.env
```

---

### “Python environment not found”

Step 6 has not been completed.
Re-run Step 6.

---

### “npm not detected”

Node.js is not installed.
Install it and re-run Step 7.

---

### “MongoDB not ready”

MongoDB is not running.
Start MongoDB first, then re-run Step 8.

---

## Minimal Version

If Python, Node.js, MongoDB are already installed and you have the `.env` file, just run:

```bash
cd /your/project/path/CompanionAI
python3.11 -m venv .backend-run-venv
source .backend-run-venv/bin/activate
pip install -r backend/requirements.txt
cd frontend/live2d-widget && npm install && cd ../..
./scripts/start_local.sh
```

Then open:

```
http://127.0.0.1:5001/
```

```
```
