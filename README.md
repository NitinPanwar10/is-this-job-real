# Is this job real?

Paste a job message and see what's really behind it, with proof for every warning. The message is shown as a printout on a desk: the proof gets highlighted and circled by hand, and a stamp gives the answer. Linked scams are pinned to a corkboard with red string.

## Run it on your Mac

**1. Start the backend.** In Terminal:

```bash
cd ~/Downloads/is-this-job-real/backend
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
open -e .env
```

Paste your Groq key after `GROQ_API_KEY=`, save and close. Then:

```bash
uvicorn app.main:app --port 8000
```

**2. Start the website.** Open a second Terminal window:

```bash
cd ~/Downloads/is-this-job-real/frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Check the claims yourself

In the backend folder, after `source .venv/bin/activate`:

```bash
python -m pytest          # all tests, a few seconds
python evaluate.py        # fixed rules only, on written test messages
python evaluate.py --ai   # rules plus the AI, about 10 minutes
```

`evaluate.py --ai` uses 80 of the requests that Groq's free plan allows per day.

## How a check works

1. **Find the facts.** Addresses, websites, phone numbers and chat names, even when invisible letters hide them.
2. **Look up the sender.** Is the website a copy of a real company's name? When was it registered (RDAP)? What's the company's real website (a built-in list, then Wikidata)? The suspicious site itself is never opened.
3. **Read the wording.** Fixed rules look for known tricks. An AI looks for the same tricks in other words or languages, and must quote the message. Quotes that aren't in the message are thrown away.
4. **Compare with reports.** Did two or more different people report the same contact details or almost the same text?
5. **Add it up.** Fixed points decide the answer. The AI alone can say "be careful", but never "scam". Without the AI, the app says "we can't tell" instead of "no warning signs".

Nothing in the app says a job is safe.

## How reports are linked

```
report -> database + outbox (saved together) -> Kafka topic "reports" -> worker -> linked group -> live map
```

- A report and its place in the queue are saved in one transaction, so a crash can't keep one and lose the other.
- A message may arrive twice after a crash. Linking the same report twice changes nothing.
- A message that keeps failing goes to `reports-failed`, so it can't block the others.
- Similar wording is found with MinHash, without comparing every pair of messages.
- The message isn't saved. Contact details are stored as keyed hashes, and the map shows only a few characters.

Without `KAFKA_SERVERS`, the website does the same steps itself. That's enough for a small site, and it's how the free online version runs.

### Run it with Kafka

```bash
brew install kafka        # or have Docker Desktop running
./kafka-test.sh
```

It starts a temporary Kafka, kills workers while they link 2,000 reports, and checks every group. A report that still isn't linked after 20 seconds goes back in the queue by itself.

To run the website with Kafka, set `KAFKA_SERVERS=localhost:9092` in `.env`, and start `python -m app.worker` in another window.

## Put it online

1. **GitHub:** create an empty repository called `is-this-job-real`. Then, in the project folder:
   ```bash
   git init && git add . && git commit -m "Is this job real?"
   git branch -M main
   git remote add origin https://github.com/NitinPanwar10/is-this-job-real.git
   git push -u origin main
   ```
2. **Database:** create a free project on https://neon.com and copy the connection string. Render's free disk is erased on every restart, so reports need this.
3. **Backend:** on https://dashboard.render.com, choose New, then Blueprint, and pick the repository. Paste the connection string into `DATABASE_URL` and your key into `GROQ_API_KEY`.
4. **Connect them:** copy your Render address into `frontend/vercel.json`, in place of `PUT-YOUR-RENDER-ADDRESS-HERE`. Commit and push.
5. **Website:** on https://vercel.com/new, import the repository and set Root Directory to `frontend`. Press Deploy.

Render's free plan sleeps when nobody visits, so the first check after a quiet time can take about a minute.

Never put your `.env` file, the connection string or your Groq key on GitHub or in a screenshot.

## Measured results

| Test | Result |
| --- | --- |
| Fixed rules on 17,014 real job ads (EMSCAD dataset) | 18 wrongly called a scam (0.11%), 8 wrongly marked careful |
| Fixed rules on 866 fake ads from the same dataset | 63 noticed (7%). Polished fake ads need the AI and the sender lookup |
| Fixed rules on 15 scam messages they had never seen | 6 noticed on the first try |
| 2,000 reports while Kafka workers were killed 24 times | All linked, 100 of 100 groups right |

The rules were adjusted after looking at samples from the ads, so expect slightly more false alarms on new ones. The written test messages are invented. After the first try, the rules were improved using those 15 as well. The crash test ran on Tansu, a Kafka-compatible server, with PostgreSQL 17.

## Not included

- Screenshots can't be checked yet, only pasted text.
- The fixed rules only understand English. Other languages depend on the AI.
- Lost passwords can't be reset, because the app doesn't ask for an email address.
- Two people working together could still report an honest sender. A bigger site would need moderators.
