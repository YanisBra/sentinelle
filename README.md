# Sentinelle

Every night, data pipelines build the recipient lists for marketing campaigns. When one of them stops, Sentinelle explains in plain French what happened, which campaign is at risk and what to do. A person approves the fix, and the pipeline runs again.

The ten brands are real and only used as examples: this independent project has no link with them. Their campaigns, customers, figures and failures are all made up. No real message is ever sent. The interface and the code comments are in French, for a French-speaking team.

## Two versions, one codebase

| | Online version | Full version, running locally |
| --- | --- | --- |
| Data | ten brands, one million customers | the same |
| Pipelines | already run, results recorded | run by Airflow |
| Database | SQLite, in memory | PostgreSQL |
| Explanation | recorded | requested from the LLM for each failure |
| "Valider la correction" (approve the fix) | shows the recorded result | really runs the pipeline again |
| Send tracking | not included | live, through Kafka |
| Failure history | 30 days, recorded | 30 days, read from PostgreSQL |
| LLM reliability | recorded measurement | the same |

## How it works

1. `fichiers_du_matin.py` generates the files received overnight, with or without a defect.
2. `airflow/dags/campagnes.py` creates one Airflow DAG per brand, in two steps: receive the file, prepare the recipients.
3. `traitements/` holds three pipelines shared by the ten brands: customer list, loyalty points, customers to win back. Each one loads its files into the database and builds the `destinataires` (recipients) table in SQL.
4. `moteur.py` keeps the log, even when the pipeline crashes.
5. `diagnostic.py` sends that log to the LLM, which explains the failure and picks a fix from the list in `catalogue.py`.
6. `serveur.py` connects the page to Airflow, Kafka and the LLM.

The page has two views: the dashboard, to spot a failure, understand it and approve the fix, and "Comment ça marche" (how it works), with the LLM reliability results.

## Data

Each brand sends its contacts: email, phone, segment (new, regular, loyal, inactive) and one consent per channel (email, SMS, push). Depending on the campaign, it also sends the last 30 days of receipts or the date of each customer's last visit.

A recipient meets three conditions: the campaign targets them, they gave their consent for this channel, and they have not unsubscribed.

## Never write to someone who said no

Unsubscribes come from the sending tool, in a separate file. Before each send, `traitements/contacts.py` checks them in SQL against the brand's file.

- A few unsubscribed people still have a consent in the file: they are removed, and the log says how many.
- They exceed 1% of consents: the brand probably sent an old file. Everything stops and a person decides.
- More than 95% of contacts have a consent: the consent column is probably wrong. Everything stops.
- An unknown value, such as `OUI` instead of `oui`, is rejected by the database. It would otherwise be ignored silently.
- An empty recipient list counts as a failure, never as a success.

## Tracking a send with Kafka

Once the list is ready, the campaign starts and each email produces an event: accepted, refused, opened or clicked. Time is accelerated: 3,000 emails per second, and opens arrive right away. The send is simulated from the number of recipients.

1. `envoi/envoyer.py` plays the sending tool and publishes each event to Kafka.
2. `envoi/suivre.py` reads Kafka continuously and stores the events in PostgreSQL.
3. `envoi/base.py` computes the alert in SQL: more than 5% of refusals over the last 1,000 emails.

Kafka separates the sender from the tracker. If the tracker stops, the send goes on, messages wait, and the tracker resumes where it left off. An event received twice is ignored thanks to the primary key.

To see it, start a send and, while it runs:

```bash
docker compose kill suivi
```

```bash
docker compose up -d suivi
```

## One month of history

`historique/` records every run, successful or not, in four tables: brands, pipelines, causes and runs. A SQL query finds the next successful run after each failure, hence the repair time, and highlights the brands where the same failure keeps coming back.

The 30 days are generated at startup. Test runs are added to them, and the "Remettre au début" (reset) button clears them.

## LLM reliability

`fiabilite/cas.py` damages files in 62 ways. For each one, the right answer is set beforehand, then checked by actually trying every fix in PostgreSQL. `fiabilite/mesurer.py` then asks the LLM three times per failure.

| | Right answers |
| --- | --- |
| First measurement, 30 failures | 78 out of 90 |
| Same 30 failures, after clarifying the prompt | 90 out of 90 |
| 32 failures never seen before, many of them traps | 90 out of 96 |

The second score is flattering, since those failures were used to clarify the prompt. The third one is the most honest: the last 24 failures were committed before the measurement, and the prompt has not changed since.

The six mistakes come from two failures:

- **Everyone marked as consenting, even those who said no.** The LLM suggested only removing the unsubscribed people. Approving it would have sent messages to people who had refused. A plain rule in the code now stops this file, whatever the LLM answers. The published score is the one measured before that rule.
- **Receipt dates written day/month/year.** The LLM suggested the fix for dates, which only covers visit dates. The pipeline would have stopped again, with no wrong list sent.

The measurement was recorded with made-up brand names, before the switch to real ones, so the result files still show them. These failures were designed for this project. The score says nothing certain about real ones.

```bash
python3 -m fiabilite.mesurer
```

## Rules

- The LLM writes no code and runs nothing: a person approves.
- The LLM only receives the log, never the files. Emails and phone numbers quoted in an error are masked first.
- Urgency is a rule, not an LLM opinion: less than 4 hours before the send.
- Loading happens in a single transaction. If the pipeline crashes, PostgreSQL keeps the last good data. Running it again creates no duplicates.

## Limits

- Four fixes are available. For anything else, the LLM should answer "none" and a person investigates.
- A file cut exactly between two lines goes unnoticed: its size should be compared with the day before.
- The displayed time is fixed: Monday 28 December 2026, 8:30.
- Airflow runs in standalone mode without a password, which is meant for trying it out, not for production. It is only reachable from the local machine.

## Running the full version

You need macOS or Windows, Docker Desktop and an LLM. On Windows, use `demarrer.cmd` and `arreter.cmd` instead of the `.sh` scripts.

```bash
./demarrer.sh
```

The page is at http://localhost:4174 and Airflow at http://localhost:8088. To stop, press Ctrl+C, then:

```bash
./arreter.sh
```

## Plugging in an LLM

The project does not depend on any provider. It calls a program named `llm.local`, to be created at the root and made executable. The program receives a JSON object with `consigne` (instructions), `question` and `format` (a JSON schema) on standard input, and returns JSON that matches the schema. It stays out of the repository, along with any key it uses.

Without it, everything works except the explanation: the page shows the raw log.

## Online version and tests

`preparer_demo.py` runs every case without Airflow and writes the online version, `page/index.html`. Its failure history comes from `historique/enregistre.json`, a copy of what PostgreSQL returns after a fresh start.

```bash
python3 preparer_demo.py
```

```bash
python3 -m unittest
```

Python 3.9 is enough. The `--llm` option requests the recorded explanations again.
