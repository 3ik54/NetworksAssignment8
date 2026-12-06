import os
import socket
from datetime import datetime, timedelta, timezone
import psycopg2
from dotenv import load_dotenv

load_dotenv()

#CONFIGURATION VARIABLES

DATABASE_URL = os.environ["DATABASE_URL"]
REMOTE_DATABASE_URL = os.environ["REMOTE_DATABASE_URL"]
PORT = int(os.environ.get("PORT", "1028"))

HOUSE_A_TOPIC = os.environ.get(
    "HOUSE_A_TOPIC",
    "eloisa.vera-martinez01@student.csulb.edu"
)
HOUSE_B_TOPIC = os.environ.get(
    "HOUSE_B_TOPIC",
    "kimmymtz4@gmail.com/dishwasher,kimmymtz4@gmail.com/fridge1,kimmymtz4@gmail.com/fridge2"
) # teammate's topic name 

#per-db table names, teammate may be using a different naming convention
LOCAL_VIRTUAL_TABLE = os.environ.get("LOCAL_VIRTUAL_TABLE", 'public."sensor_data_virtual"')
REMOTE_VIRTUAL_TABLE = os.environ.get("REMOTE_VIRTUAL_TABLE", 'public."sensor_data_virtual"') # teammates table name

PST = timezone(timedelta(hours=-8))  # Pacific Standard Time (PST) offset
SHARING_START = int(datetime.strptime(
    os.environ.get("SHARING_START", "2026-11-25 14:30:00"), "%Y-%m-%d %H:%M:%S").replace(tzinfo=PST).timestamp()) #epoch seconds

MAINS_VOLTAGE = float(os.environ.get("MAINS_VOLTAGE", "120"))  # Default to 120V if not set
MAX_DT_SECONDS = float(os.environ.get("MAX_DT_SECONDS", "300"))  # Default to 300 seconds 
LITERS_TO_GALLONS = 0.264172  # Conversion factor from liters to gallons

# DEVICE METADATA

DEVICE_TYPES = {
    "fridge": {
        "board_keywords": ["refrigerator", "fridge"],
        "moisture_keys": [
            "Moisture Meter - Refrigerator_Moisture 1 cf571877-f569-422b-887c-b19fe36daded",
            # INSERT house b - teammate names
            "NewMoisture",
            "NewMoisture2"
        ],
    },

    "dishwasher": {
        "board_keywords": ["dishwasher"],
        "water_keys": [
            "YF-S201 - Dishwasher_Water_Consumption",
            # INSERT house b - teammate names
            "WaterConsumptionNew"
        ],
    },

    "electricity": {
        "board_keywords": ["refrigerator", "dishwasher", "fridge"],
        "ammeter_keys": [
            "Refrigerator_Current_2",
            "ACS712 - Refrigerator_Current",
            "ACS712 - Dishwasher_Current",
            # INSERT house b - teammate names
            "Ammeter2New",
            "NewAmmeter",
            "NewAmmeter3"
            
        ],
    },
}

QUERIES = {
    "1": "What is the average moisture inside our kitchen fridge in the past hourse, week, and month?",
    "2": "What is the average water consumption per cycle across our smart dishwashers in the past hour, week, and month?",
    "3": "Which house consumed more electricity in the past 24 hours, and by how much?",
}
QUERY_LOOKUP = {" ".join(t.lower().split()): n for n, t in QUERIES.items()}
INVALID_MSG = "Sorry, this query cannot be processed. Please try one of the supported queries."

# DATABASE CONNECTIONS

try:
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    print("Connected to local database successfully!")
except Exception as e:
    print("Failed to connect to local database." + str(e))
    raise SystemExit(1)

remote_conn = None
remote_cursor = None
if REMOTE_DATABASE_URL:
    try:
        remote_conn = psycopg2.connect(REMOTE_DATABASE_URL)
        remote_cursor = remote_conn.cursor()
        print("Connected to teammate's (remote) database successfully!")
    except Exception as e:
        print("Remote DB unavailable: " + str(e))

# UTILITY FUNCTIONS

def now_s():
    return int(datetime.now(tz=timezone.utc).timestamp())

def to_pst(sec):
    return datetime.fromtimestamp(sec, tz=PST).strftime("%Y-%m-%d %H:%M:%S PST")

# SQL CONSTRUCTION

def build_filter(board_keywords, payload_keys, house_topic, t_start, t_end):
    params = {"t0": t_start, "t1": t_end}
    boards, keys, topics = [], [], []
    for i, t in enumerate(house_topic.split(",")):
        params[f"topic{i}"] = f"%{t.strip().lower()}%"
        topics.append(f"LOWER(payload->>'topic') LIKE %(topic{i})s")
    for i, b in enumerate(board_keywords):
        params[f"b{i}"] = f"%{b}%"
        boards.append(f"(payload->>'board_name' ILIKE %(b{i})s)")
    for i, k in enumerate(payload_keys):
        params[f"k{i}"] = k
        keys.append(f"(payload->>%(k{i})s) IS NOT NULL")
    where = (
        f"({' OR '.join(topics)})"
        f"AND ({' OR '.join(boards) or 'FALSE'}) "
        "AND (payload->>'timestamp')::numeric BETWEEN %(t0)s AND %(t1)s "
        f"AND ({' OR '.join(keys) or 'FALSE'}) "
    )
    return where, params

def value_expr(payload_keys):
    return " + ".join(f"COALESCE((payload->>%(k{i})s)::numeric, 0)" 
                       for i in range(len(payload_keys))) or "0"


def run_sql(cursor, sql, params):
    try:
        cursor.execute(sql, params)
        return cursor.fetchone()
    except Exception as e:
        print("query error:", e)
        try:
            cursor.connection.rollback()
        except Exception:
            pass
        return None

# AGGREGATIONS

def aggregate_sum(cursor, table, board_keywords, payload_keys, house_topic, t_start, t_end):
    if cursor is None:
        return 0.0, 0, False
    where, params = build_filter(board_keywords, payload_keys, house_topic, t_start, t_end)
    sql = f"SELECT SUM({value_expr(payload_keys)}), COUNT(*) FROM {table} WHERE {where}"
    for i, k in enumerate(payload_keys):
        params[f"k{i}"] = k
    row = run_sql(cursor, sql, params)
    if row is None:
        return 0.0, 0, False
    return (float(row[0]) if row[0] is not None else 0.0), int(row[1]), True

def aggregate_kwh(cursor, table, board_keywords, payload_keys, house_topic, t_start, t_end):
    if cursor is None:
        return 0.0, 0, False
    where, params = build_filter(board_keywords, payload_keys, house_topic, t_start, t_end)
    where, params = build_filter(board_keywords, payload_keys, house_topic, t_start, t_end)
    params["volts"] = MAINS_VOLTAGE
    params["cap"] = MAX_DT_SECONDS
    
    sql = f"""
        SELECT COALESCE(SUM(amps * %(volts)s * LEAST(dt, %(cap)s)) / 3600.0, 0), COUNT(*)
        FROM(
            SELECT ABS({value_expr(payload_keys)}) AS amps,
                   COALESCE(LEAD((payload->>'timestamp')::numeric)
                            OVER (PARTITION BY payload->>'board_name' 
                                  ORDER BY (payload->>'timestamp')::numeric) 
                                  - (payload->>'timestamp')::numeric, 0) AS dt
            FROM {table}
            WHERE {where}
        ) readings
    """
    row = run_sql(cursor, sql, params)
    if row is None:
        return 0.0, 0, False
    return float(row[0]), int(row[1]), True

# DISTRIBUTED RETRIEVAL

def get_house(agg, board_keywords, payload_keys, house_topic, is_partner, t_start, t_end):
    if not is_partner:
        v, n, ok = agg(cursor, LOCAL_VIRTUAL_TABLE, board_keywords, payload_keys, house_topic, t_start, t_end)
        return v, n, "complete: own data in local DB" + (""if ok else" (QUERY FAILED)")

    if t_start >= SHARING_START:
        v, n, ok = agg(cursor, LOCAL_VIRTUAL_TABLE, board_keywords, payload_keys, house_topic, t_start, t_end)
        return v, n, "complete: window is after sharing began -> local replica only, remote DB not used" + (""if ok else" (QUERY FAILED)")

    #window reaches back before dsharing began -> local DB is missing teammate's data 
    pre_end = min(t_end, SHARING_START - 1)
    pre_v, pre_n, pre_ok = agg(remote_cursor, REMOTE_VIRTUAL_TABLE, board_keywords, payload_keys, house_topic, t_start, pre_end)
    post_v, post_n, post_ok  = (0.0, 0, True)
    if t_end >= SHARING_START:
        post_v, post_n, post_ok = agg(cursor, LOCAL_VIRTUAL_TABLE, board_keywords, payload_keys, house_topic, SHARING_START, t_end)

    note = (f"merged: {pre_n} pre-sharing readings from remot DB +"
            f" {post_n} post-sharing readings from local replica" )
    if not pre_ok:
        note += " *** INCOMPLETE: remote DB unavailable or query failed ***"
    if not post_ok:
        note += " *** local replica query failed ***"
    return pre_v + post_v, pre_n + post_n, note

# QUERY HANDLERS
WINDOWS = [("Past hour", 1), ("Past week", 7 * 24), ("Past month", 30 * 24)]

def run_window(board_keywords, payload_keys, hours, unit_label, convert):

    t_end = now_s()
    t_start = t_end - hours * 3600

    a_t, a_n, a_note = get_house(aggregate_sum, board_keywords, payload_keys, HOUSE_A_TOPIC, False, t_start, t_end)
    b_t, b_n, b_note = get_house(aggregate_sum, board_keywords, payload_keys, HOUSE_B_TOPIC, True, t_start, t_end)

    total_n = a_n + b_n
    a_avg = convert(a_t / a_n) if a_n else 0
    b_avg = convert(b_t / b_n) if b_n else 0
    combined = convert((a_t + b_t) / total_n) if total_n else 0

    return (
        f" Window: {to_pst(t_start)} -> {to_pst(t_end)}\n"
        f" House A: {a_avg:.2f} {unit_label} (from {a_n} readings) [{a_note}]\n"
        f" House B: {b_avg:.2f} {unit_label} (from {b_n} readings) [{b_note}]\n"
        f" Combined: {combined:.2f} {unit_label} (from {total_n} readings)"
    )

def query_fridge_moisture():
    fr = DEVICE_TYPES["fridge"]
    parts = ["Average fridge moisture (relative humidity)"]
    for label, hours in WINDOWS:
        parts += ["", f"[{label}]",
                  run_window(fr["board_keywords"], fr["moisture_keys"], hours, "%RH", lambda x: x)]
    return "\n".join(parts)

def query_dishwasher_water():
    dw = DEVICE_TYPES["dishwasher"]
    to_gal = lambda liters: liters * LITERS_TO_GALLONS
    parts = ["Average dishwasher water consumption per cycle (US gallons)"]
    for label, hours in WINDOWS:
        parts += ["", f"[{label}]", 
                  run_window(dw["board_keywords"], dw["water_keys"], hours, "gal/cycle", to_gal)]
    return "\n".join(parts)

def query_house_electricity():
    el = DEVICE_TYPES["electricity"]
    t_end = now_s()
    t_start = t_end - 24 * 3600

    a_t, a_n, a_note = get_house(aggregate_kwh, el["board_keywords"], el["ammeter_keys"],
                                 HOUSE_A_TOPIC, False, t_start, t_end)
    b_t, b_n, b_note = get_house(aggregate_kwh, el["board_keywords"], el["ammeter_keys"],
                                 HOUSE_B_TOPIC, True, t_start, t_end)

    if a_n == 0 and b_n == 0:
        return "No electricity data for either house in the past 24 hours."

    diff = abs(a_t - b_t)
    winner = "House A" if a_t >= b_t else "House B"
    loser = "House B" if winner == "House A" else "House A"
    pct = (diff / min(a_t, b_t) * 100) if min(a_t, b_t) > 0 else float("inf")
    lines = [
        f"Electricity past 24 hours ({to_pst(t_start)} to {to_pst(t_end)}):",
        f"  House A: {a_t:.3f} kWh ({a_n} readings) [{a_note}]",
        f"  House B: {b_t:.3f} kWh ({b_n} readings) [{b_note}]",
        f"  {winner} used {diff:.3f} kWh more than {loser} ({pct:.1f}% higher).",
    ]
    if pct >= 25:
        lines.append(f"  Note: {winner} appears to be using an unusually high amount (>=25% above {loser}).")
    return "\n".join(lines)

HANDLERS = {"1": query_fridge_moisture, "2": query_dishwasher_water, "3": query_house_electricity}

def process_query(text):
    key = text.strip()
    choice = key if key in HANDLERS else QUERY_LOOKUP.get(" ".join(key.lower().split()))
    if choice is None:
        return INVALID_MSG
    return HANDLERS[choice]()

# TCP SERVER

myTCPSocket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
myTCPSocket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
myTCPSocket.bind(('0.0.0.0', PORT))
myTCPSocket.listen(5)
print("Server is ready to receive on port " + str(PORT))

try:
    while True:                                   # keep serving new clients, one at a time
        incomingSOCKET, incomingAddress = myTCPSocket.accept()
        print("Connection from: " + str(incomingAddress))

        try:
            while True:
                myData = incomingSOCKET.recv(4096).decode("utf-8")
                if not myData:
                    print("Client has cleanly disconnected.")
                    break

                print("Client query: " + myData)
                try:
                    responseMessage = process_query(myData)
                except Exception as e:            # a DB/logic error must not kill the server
                    responseMessage = "Server error while processing the query: " + str(e)

                
                payload = responseMessage.encode("utf-8")
                incomingSOCKET.sendall(len(payload).to_bytes(4, "big") + payload)

        except (BrokenPipeError, ConnectionError):
            print("The client disconnected abruptly.")
        finally:
            incomingSOCKET.close()
            print("Waiting for a new client...")

except KeyboardInterrupt:
    print("\nServer shutting down.")
finally:
    myTCPSocket.close()
    cursor.close()
    conn.close()
    if remote_conn:
        remote_cursor.close()
        remote_conn.close()
