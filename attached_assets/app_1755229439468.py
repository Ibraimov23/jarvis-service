import requests
import json
from flask import Flask, request
import xmltodict
from datetime import datetime
from pytz import timezone
from dateutil import parser

app = Flask(__name__)
api = 'https://jarvis.bitrix24.ru/rest/1/d9p8x0r4h3twl9q9/'
dialogID = 'chat2'

employees = {}

def log_event(event):
    cleanup_employees()
    ac_event = event.get("AccessControllerEvent", {}) 
    employeeid = ac_event.get("employeeNoString", "пусто")
    employeeid_str = ac_event.get("employeeNoString")
    if employeeid_str is None or employeeid_str == "пусто":
        print("Ошибка: не получен ID сотрудника")
        return
    else:
        try:
            employeeid = int(employeeid_str)
        except ValueError:
            print(f"Ошибка: неверный формат ID сотрудника: {employeeid_str}")
            return
    name = ac_event.get("name", "пусто")
    cardno = ac_event.get("cardNo", "пусто")
    eventState = ac_event.get("subEventType")
    timestr = event.get("dateTime", event.get("Time", "пусто"))
    print('Данные получены, проверка данных.....')
    if checkinside(timestr, name, employeeid):
        print('Проверка данных завершена, отправка в битрикс24....')
        if checkinbreak(timestr, name, employeeid):
            lunch_break(employeeid)
        if checkincontinue(timestr, name, employeeid):
            start_work(employeeid)
        if send_bitrix24(employeeid):
            print('Отправка в битрикс успешно завершена...')
            employees[employeeid] = datetime.now(timezone('Asia/Bishkek')).date()
    elif checkoutside(timestr, name, employeeid):
        close_work(employeeid)
    print(f"Дата: [{timestr}] | ID сотрудника: {employeeid} | Имя сотрудника: {name} | Карта: {cardno} | Статус проверки {eventState}")

@app.route('/handle-event', methods=['POST'])
def handle_event():
    print('Ожидание получение данных.....')
    if request.is_json:
        data = request.get_json()
    else:
        if request.form:
            data = request.form.to_dict()
        else:
            try:
                data = xmltodict.parse(request.data.decode("utf-8", errors="ignore"))
            except:
                data = {"raw": request.data.decode("utf-8", errors="ignore")}
    if isinstance(data, dict) and "event_log" in data:
        try:
            eventlog = json.loads(data["event_log"])
            log_event(eventlog)
        except json.JSONDecodeError:
            print("Не удалось распарсить event_log как JSON:", data["event_log"])
    else:
        if isinstance(data, dict):
            def find_event(d):
                for k, v in d.items():
                    if isinstance(v, dict):
                        if "eventType" in v or "Type" in v:
                            return v
                        res = find_event(v)
                        if res:
                            return res
                return None

            eventdata = find_event(data)
            if eventdata:
                log_event(eventdata)
            else:
                print("Получены данные:", json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print("Получены данные необработанные:", data)
    return "OK", 200

def checkinside(timestr, name, employeeid):
    dt = parser.isoparse(timestr).astimezone(timezone('Asia/Bishkek'))
    status = time_tracking(employeeid)
    print('Статус рабочего дня....', status)
    return (9 <= dt.hour < 18) and name not in (None, 'пусто') and status == 'CLOSED' and (employeeid not in employees or employees[employeeid] != dt.date())

def checkoutside(timestr, name, employeeid):
    dt = parser.isoparse(timestr).astimezone(timezone('Asia/Bishkek'))
    status = time_tracking(employeeid)
    print('Статус рабочего дня....', status)
    return ((dt.hour < 9) or (dt.hour >= 18)) and name not in (None, 'пусто') \
        and status == 'OPENED' \
        and (employeeid not in employees or employees[employeeid] != dt.date())

def checkinbreak(timestr, name, employeeid):
    dt = parser.isoparse(timestr).astimezone(timezone('Asia/Bishkek'))
    status = time_tracking(employeeid)
    print('Статус рабочего дня....', status)
    return (13 <= dt.hour < 14) and name not in (None, 'пусто') \
           and status == 'OPENED' \
           and (employeeid not in employees or employees[employeeid] != dt.date())

def checkincontinue(timestr, name, employeeid):
    dt = parser.isoparse(timestr).astimezone(timezone('Asia/Bishkek'))
    status = time_tracking(employeeid)
    print('Статус рабочего дня....', status)
    return (14 <= dt.hour < 15) and name not in (None, 'пусто') \
           and status == 'PAUSED' \
           and (employeeid not in employees or employees[employeeid] != dt.date())

def send_bitrix24(employeeid):
    print('Отправка в битрикс.....')
    user = get_user(employeeid)
    if(user == 'Пользователь не найден'):
        return False
    if send_message(firstname=user['name'], lastname=user['surname']):
        start_work(employeeid)
        return True
    else:
        return False

def time_tracking(employeeid):
    print('Проверка запущеного рабочего дня.....')
    resp = requests.get(f"{api}timeman.status", params={"USER_ID": employeeid})
    data = resp.json()
    return data.get('result', {}).get('STATUS')

def get_user(employeeid):
    resp = requests.get(f"{api}user.get", params={"ID": employeeid})
    data = resp.json()
    if data.get("result"):
        user = data["result"][0]
        return {'name': user.get("NAME", "Неизвестно"), 'surname': user.get("LAST_NAME", "Неизвестно")}
    else:
        return "Пользователь не найден"
    
def send_message(firstname, lastname):
    dt = datetime.now(timezone('Asia/Bishkek'))
    if dt.hour < 9:
        message = f"{firstname} {lastname} на рабочем месте"
    else:
        late_hours = (dt - dt.replace(hour=9, minute=0, second=0, microsecond=0)).seconds // 3600
        late_minutes = ((dt - dt.replace(hour=9, minute=0, second=0, microsecond=0)).seconds % 3600) // 60
        message = f"{firstname} {lastname} опоздал на {late_hours} ч {late_minutes} мин"
    resp = requests.post(
        f"{api}im.message.add",
        params={"DIALOG_ID": dialogID, "MESSAGE": message}
    )
    return resp.status_code == 200

def start_work(employeeid):
    resp = requests.post(f"{api}timeman.open", params={"USER_ID": employeeid})
    if resp.status_code == 200:
        return 'Успешно начат рабочий день'
    return 'Произошла ошибка при запуске рабочего дня'

def cleanup_employees():
    today = datetime.now(timezone('Asia/Bishkek')).date()
    employees_to_remove = [emp_id for emp_id, emp_date in employees.items() if emp_date != today]
    for emp_id in employees_to_remove:
        del employees[emp_id]

def close_work(employeeid):
    resp = requests.post(f"{api}timeman.close", params={"USER_ID": employeeid})
    if resp.status_code == 200:
        print(f"Рабочий день сотрудника {employeeid} успешно закрыт")
        return True
    print(f"Ошибка при закрытии рабочего дня сотрудника {employeeid}: {resp.text}")
    return False

def lunch_break(employeeid):
    resp = requests.post(f"{api}timeman.pause", params={"USER_ID": employeeid})
    if resp.status_code == 200:
        print(f"Рабочий день сотрудника {employeeid} успешно остановлен")
        return True
    print(f"Ошибка при рстановки рабочего дня сотрудника {employeeid}: {resp.text}")
    return False

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=443, ssl_context=('cert.pem', 'key.pem'))
