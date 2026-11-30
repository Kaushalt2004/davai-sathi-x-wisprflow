"""Medicine schedules, dashboard projections and auditable check-in turns."""
import json
from datetime import datetime, timedelta

from fastapi import HTTPException

from . import conversation as voice
from . import db


def materialize(conn, parent_id):
    current = db.today()
    make_id = getattr(conn, "random_id_sql", "lower(hex(randomblob(16)))")
    for offset in range(6, -1, -1):
        day = str(current - timedelta(days=offset))
        conn.execute(
            f"""INSERT INTO doses (id,parent_id,medicine_id,day,time,name,dose,pills)
               SELECT {make_id},m.parent_id,m.id,?,s.time,s.name,s.dose,s.pills
               FROM schedules s JOIN medicines m ON m.id=s.medicine_id
               WHERE m.parent_id=? AND s.start_day<=? AND (s.end_day IS NULL OR s.end_day>?)
               ON CONFLICT(medicine_id,day,time) DO NOTHING""", (day, parent_id, day, day),
        )


def medicine_save(conn, parent_id, form, existing=None):
    key = existing["id"] if existing else db.identifier()
    fields = (form.name, form.dose, form.time, form.period, form.pills, form.remaining, form.threshold)
    if existing:
        conn.execute(
            """UPDATE medicines SET name=?,dose=?,time=?,period=?,pills=?,remaining=?,threshold=?,revision=revision+1
               WHERE id=?""", (*fields, key),
        )
    else:
        conn.execute(
            """INSERT INTO medicines(id,parent_id,name,dose,time,period,pills,remaining,threshold)
               VALUES(?,?,?,?,?,?,?,?,?)""", (key, parent_id, *fields),
        )
    if not existing or any(existing[field] != getattr(form, field) for field in ("name", "dose", "time", "pills")):
        day = str(db.today() + timedelta(days=bool(existing)))
        conn.execute("DELETE FROM schedules WHERE medicine_id=? AND start_day>=?", (key, day))
        conn.execute("UPDATE schedules SET end_day=? WHERE medicine_id=? AND end_day IS NULL", (day, key))
        conn.execute(
            "INSERT INTO schedules VALUES(?,?,?,?,?,?,NULL)", (key, form.name, form.dose, form.time, form.pills, day),
        )
    inventory_alert(conn, parent_id, key)
    return key


def inventory_alert(conn, parent_id, med_id):
    med = conn.execute("SELECT * FROM medicines WHERE id=?", (med_id,)).fetchone()
    if not med["active"]:
        return False
    if med["remaining"] > med["threshold"]:
        conn.execute(
            """UPDATE alerts SET acknowledged=1 WHERE parent_id=? AND kind='refill'
               AND dedupe LIKE ? AND acknowledged=0""", (parent_id, f"refill:{med_id}:%"),
        )
        return False
    seen = conn.execute(
        """SELECT id FROM alerts WHERE parent_id=? AND kind='refill' AND dedupe LIKE ? AND acknowledged=0""",
        (parent_id, f"refill:{med_id}:%"),
    ).fetchone()
    if not seen:
        db.alert(conn, parent_id, "refill", "warning",
                 f'{med["name"]} is at or below its refill threshold. {med["remaining"]} pills on record.',
                 f"refill:{med_id}:{db.identifier()}")
    return True


def next_dose(conn, parent_id):
    current = str(db.today())
    pending = conn.execute(
        """SELECT * FROM doses WHERE parent_id=? AND day=? AND status<>'TAKEN' ORDER BY time""",
        (parent_id, current),
    ).fetchall()
    clock = db.now().astimezone(db.IST).strftime("%H:%M")
    actionable = [row for row in pending if row["status"] in ("PENDING", "UNSURE", "WILL_TAKE_LATER")]
    overdue = [row for row in actionable if row["time"] <= clock]
    upcoming = [row for row in actionable if row["time"] > clock]
    return (overdue or upcoming or pending or [None])[0]


def checkin_state(conn, row):
    if row is None:
        return None
    dose = conn.execute("SELECT * FROM doses WHERE id=?", (row["dose_id"],)).fetchone()
    return {
        "id": row["id"], "stage": row["stage"], "prompt": row["prompt"], "dose": decode(dose),
        "requested": bool(row["requested"]), "attempt": row["silences"] + 1, "revision": row["revision"],
        "language": row["language"] or conn.execute(
            "SELECT language FROM parents WHERE id=?", (row["parent_id"],),
        ).fetchone()["language"],
    }


def decode(row):
    if row is None:
        return None
    result = dict(row)
    result.pop("cognitive_metadata", None)
    for field in ("symptoms", "problems"):
        if field in result:
            result[field] = json.loads(result[field])
    return result


def dashboard(conn, user):
    parent_id = user["parent_id"]
    materialize(conn, parent_id)
    current_day = str(db.today())
    history = [decode(row) for row in conn.execute(
        "SELECT * FROM doses WHERE parent_id=? AND day BETWEEN ? AND ? ORDER BY day DESC,time",
        (parent_id, str(db.today() - timedelta(days=6)), current_day),
    )]
    today = [dose for dose in history if dose["day"] == current_day]
    response = {
        "date": current_day, "timezone": "Asia/Kolkata", "account": {"email": user["email"], "role": user["role"]},
        "parent": dict(conn.execute("SELECT * FROM parents WHERE id=?", (parent_id,)).fetchone()),
        "medicines": [dict(row) for row in conn.execute(
            "SELECT * FROM medicines WHERE parent_id=? AND active=1 ORDER BY time", (parent_id,),
        )],
        "today": today, "next": decode(next_dose(conn, parent_id)),
        "checkin": checkin_state(conn, active_checkin(conn, parent_id)),
    }
    if user["role"] == "caregiver":
        response.update({
            "history": history,
            "conversations": [decode(row) for row in conn.execute(
                "SELECT * FROM episodes WHERE parent_id=? ORDER BY created_at DESC,id DESC LIMIT 60", (parent_id,),
            )],
            "alerts": [dict(row) for row in conn.execute(
                "SELECT * FROM alerts WHERE parent_id=? ORDER BY id DESC LIMIT 100", (parent_id,),
            )],
        })
    return response


def active_checkin(conn, parent_id):
    return conn.execute(
        "SELECT * FROM checkins WHERE parent_id=? AND stage<>'done' AND started_at>=? ORDER BY started_at DESC LIMIT 1",
        (parent_id, (db.now() - timedelta(minutes=30)).isoformat()),
    ).fetchone()


def start(conn, user, dose_id):
    parent_id = user["parent_id"]
    materialize(conn, parent_id)
    existing = active_checkin(conn, parent_id)
    if existing:
        if dose_id and existing["dose_id"] != dose_id:
            raise HTTPException(409, "Another check-in is already in progress")
        return checkin_state(conn, existing)
    if dose_id:
        dose = conn.execute(
            "SELECT * FROM doses WHERE id=? AND parent_id=? AND day=? AND status<>'TAKEN'",
            (dose_id, parent_id, str(db.today())),
        ).fetchone()
        if not dose:
            raise HTTPException(404, "Dose unavailable for check-in")
    else:
        dose = next_dose(conn, parent_id)
    parent = conn.execute("SELECT * FROM parents WHERE id=?", (parent_id,)).fetchone()
    provider, remembered = voice.recall(conn, parent_id, dose)
    prompt = voice.opening(parent, dose, remembered)
    checkin_id, requested = db.identifier(), user["role"] == "caregiver"
    conn.execute(
        "INSERT INTO checkins(id,parent_id,dose_id,started_at,stage,prompt,requested,language) VALUES(?,?,?,?,?,?,?,?)",
        (checkin_id, parent_id, dose["id"] if dose else None, db.stamp(), "answer", prompt, int(requested), parent["language"]),
    )
    voice.record(conn, parent_id, checkin_id, dose["id"] if dose else None, "prompt", "", None, [], "prompt", prompt)
    if requested:
        db.queue(conn, parent_id, "parent", "checkin")
    row = conn.execute("SELECT * FROM checkins WHERE id=?", (checkin_id,)).fetchone()
    return {**checkin_state(conn, row), "memory_provider": provider}


def save_dose(conn, dose, status, symptoms):
    if dose["status"] == "TAKEN":
        return False
    old = json.loads(dose["symptoms"])
    conn.execute(
        "UPDATE doses SET status=?,confirmed_at=?,symptoms=? WHERE id=?",
        (status, None if status == "NO_RESPONSE" else db.stamp(), json.dumps(list(dict.fromkeys(old + symptoms))), dose["id"]),
    )
    parent_id, med_id = dose["parent_id"], dose["medicine_id"]
    if status == "TAKEN" and not dose["inventory_applied"]:
        conn.execute("UPDATE doses SET inventory_applied=1 WHERE id=?", (dose["id"],))
        conn.execute(
            """UPDATE medicines SET remaining=CASE WHEN remaining>=? THEN remaining-? ELSE 0 END
               WHERE id=?""",
            (dose["pills"], dose["pills"], med_id),
        )
        return inventory_alert(conn, parent_id, med_id)
    if status == "NOT_TAKEN":
        previous = conn.execute(
            """SELECT status FROM doses WHERE medicine_id=? AND (day< ? OR (day=? AND time<?))
               ORDER BY day DESC,time DESC LIMIT 1""",
            (med_id, dose["day"], dose["day"], dose["time"]),
        ).fetchone()
        if previous and previous["status"] == "NOT_TAKEN":
            db.alert(conn, parent_id, "missed", "warning",
                     f'Two consecutive doses of {dose["name"]} were reported as not taken.', f'missed:{dose["id"]}')
    return False


def turn(conn, user, checkin_id, form, hints=None):
    parent_id = user["parent_id"]
    checkin = conn.execute("SELECT * FROM checkins WHERE id=? AND parent_id=?", (checkin_id, parent_id)).fetchone()
    if not checkin:
        raise HTTPException(404, "Check-in unavailable")
    prior = conn.execute("SELECT response FROM turn_responses WHERE checkin_id=? AND request_id=?",
                         (checkin_id, form.request_id)).fetchone()
    if prior:
        return json.loads(prior["response"])
    if checkin["stage"] == "done" or checkin["started_at"] < (db.now() - timedelta(minutes=30)).isoformat():
        raise HTTPException(409, "Check-in ended. Start a new check-in.")
    if form.revision != checkin["revision"]:
        raise HTTPException(409, "This check-in changed on another device. Review the current question.")
    parent = conn.execute("SELECT * FROM parents WHERE id=?", (parent_id,)).fetchone()
    language = checkin["language"] or parent["language"]
    messages = voice.LANG[language]
    dose = conn.execute("SELECT * FROM doses WHERE id=?", (checkin["dose_id"],)).fetchone()
    names = [voice.normalized(row["name"]) for row in conn.execute(
        "SELECT name FROM medicines WHERE parent_id=? AND active=1 AND name<>?",
        (parent_id, dose["name"] if dose else ""),
    )]
    confidence = (form.confidence if form.confidence is not None else 0) if form.kind == "speech" else None
    status, symptoms = voice.analyze(form.text, confidence, dose["name"] if dose else "", names)
    llm_urgent = False
    if hints:
        # The LLM only fills gaps: it may add symptoms or raise urgency, and may settle an answer the rules
        # found unclear. It never overrides a status the rules were sure about, and never clears an alarm.
        symptoms = list(dict.fromkeys(symptoms + hints["symptoms"]))
        llm_urgent = hints["intent"] == "emergency"
        if status == "UNSURE" and (confidence is None or confidence >= .65):
            status = {"took_dose": "TAKEN", "yes": "TAKEN", "not_taken": "NOT_TAKEN", "no": "NOT_TAKEN",
                      "take_later": "WILL_TAKE_LATER"}.get(hints["intent"], status)
    silences, unclear = checkin["silences"], checkin["unclear"]
    stage, kind = checkin["stage"], "answer"
    certainty = "uncertain" if confidence is not None and confidence < .65 else "self_report"
    urgent = llm_urgent or any(voice.SYMPTOMS.get(symptom, (False,))[0] for symptom in symptoms)
    if form.kind != "silence":
        silences = 0
    if urgent:
        db.alert(conn, parent_id, "urgent", "urgent",
                 "Potentially urgent symptom reported: " + ", ".join(symptoms) + ".", f"urgent:{checkin_id}")
    if form.kind == "silence":
        kind, status, certainty = "silence", None, "unobserved"
        silences += 1
        if silences == 1:
            reply = messages["again"] + checkin["prompt"]
        else:
            stage, reply = "done", messages["silent"]
            if checkin["stage"] == "answer":
                status = "NO_RESPONSE"
                if dose:
                    save_dose(conn, dose, status, [])
            db.alert(conn, parent_id, "no_response", "warning",
                     "No response after two check-in attempts.", f"no-response:{checkin_id}")
    elif stage == "followup":
        if form.kind != "speech" and form.kind != "text":
            raise HTTPException(409, "Use speech or text for the follow-up.")
        kind, status, stage, reply = "followup", None, "done", messages["end"]
        if dose:
            conn.execute("UPDATE doses SET notes=? WHERE id=?", (form.text, dose["id"]))
    else:
        clarifying = False
        if form.kind in ("yes", "no"):
            form.text = {"yes": "Yes, I took it", "no": "No, I have not taken it"}[form.kind]
            status = "TAKEN" if form.kind == "yes" else "NOT_TAKEN"
        if not dose:
            status, reply, stage = None, messages["recorded"], "done"
        elif status == "UNSURE" and not unclear and not urgent and (not symptoms or certainty == "uncertain"):
            unclear, reply, clarifying = 1, messages["clarify"], True
        else:
            stage = "done"
            low = save_dose(conn, dose, status, symptoms)
            if status in ("TAKEN", "NOT_TAKEN", "WILL_TAKE_LATER"):
                certainty = "confirmed"
            reply = messages["unknown"] if status == "UNSURE" else messages["recorded"]
            if status == "TAKEN":
                reply = messages["taken"].format(medicine=dose["name"])
            if low:
                reply += " " + messages["low"]
        if symptoms and not urgent and not clarifying and certainty != "uncertain":
            stage, silences = "followup", 0
            reply += " " + messages["follow"].format(symptom=voice.symptom_name(symptoms[0], language))
    if status == "UNSURE" and not symptoms:
        certainty = "uncertain"
    if urgent:
        stage, reply = "done", messages["urgent"]
    conn.execute(
        "UPDATE checkins SET stage=?,silences=?,unclear=?,prompt=?,requested=0,revision=revision+1 WHERE id=?",
        (stage, silences, unclear, reply, checkin_id),
    )
    voice.record(conn, parent_id, checkin_id, checkin["dose_id"], kind, form.text, status, symptoms, certainty, reply)
    current = conn.execute("SELECT * FROM checkins WHERE id=?", (checkin_id,)).fetchone()
    result = {**checkin_state(conn, current), "urgent": urgent, "status": status, "symptoms": symptoms}
    conn.execute("INSERT INTO turn_responses VALUES(?,?,?)", (checkin_id, form.request_id, json.dumps(result)))
    return result


def demo_seed(conn, parent_id):
    from types import SimpleNamespace

    medicines = (
        SimpleNamespace(name="BP tablet", dose="5mg", time="08:00", period="morning", pills=1, remaining=12, threshold=5),
        SimpleNamespace(name="Sugar tablet", dose="500mg", time="20:00", period="night", pills=1, remaining=4, threshold=5),
    )
    keys = [medicine_save(conn, parent_id, form) for form in medicines]
    conn.execute("UPDATE schedules SET start_day=? WHERE medicine_id IN (?,?)",
                 (str(db.today() - timedelta(days=3)), *keys))
    materialize(conn, parent_id)
    for index, offset, status, symptoms, transcript, followup in [
        (0, 2, "TAKEN", ["dizziness"], "BP tablet घेतली, पण थोडी चक्कर आली.", "सकाळपासून चक्कर येत होती."),
        (1, 1, "NOT_TAKEN", [], "रात्रीची गोळी घेतली नाही.", ""),
    ]:
        day = db.today() - timedelta(days=offset)
        dose = conn.execute("SELECT * FROM doses WHERE medicine_id=? AND day=?", (keys[index], str(day))).fetchone()
        when = datetime.fromisoformat(f'{day}T{dose["time"]}').replace(tzinfo=db.IST).astimezone(db.timezone.utc).isoformat()
        conn.execute("UPDATE doses SET status=?,symptoms=?,confirmed_at=?,notes=?,inventory_applied=? WHERE id=?",
                     (status, json.dumps(symptoms), when, followup, int(status == "TAKEN"), dose["id"]))
        voice.record(conn, parent_id, None, dose["id"], "answer", transcript, status, symptoms, "confirmed",
                     "तुमचं उत्तर नोंदवलं आहे.", demo=1, created=when)
        if followup:
            voice.record(conn, parent_id, None, dose["id"], "followup", followup, None, symptoms, "self_report",
                         "धन्यवाद.", demo=1, created=when)
