import requests
import json
import os
import logging
from flask import Flask, request, render_template, jsonify
import xmltodict
from datetime import datetime
from pytz import timezone
from dateutil import parser
from werkzeug.middleware.proxy_fix import ProxyFix

# Configure logging
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Create Flask app
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "default_secret_key_for_development")
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# Configuration
api = os.environ.get("BITRIX24_API", 'https://jarvis.bitrix24.ru/rest/1/d9p8x0r4h3twl9q9/')
dialogID = os.environ.get("DIALOG_ID", 'chat2')

# Global variables
employees = {}
event_logs = []

@app.route('/')
def index():
    """Main dashboard page"""
    return render_template('index.html', 
                         employees_count=len(employees),
                         recent_events=event_logs[-10:] if event_logs else [])

@app.route('/logs')
def logs():
    """Logs page"""
    return render_template('logs.html', logs=event_logs)

@app.route('/api/status')
def api_status():
    """API status endpoint"""
    return jsonify({
        'status': 'running',
        'employees_tracked': len(employees),
        'recent_events_count': len(event_logs),
        'bitrix_api_url': api,
        'dialog_id': dialogID
    })

@app.route('/api/logs')
def api_logs():
    """API endpoint for logs"""
    return jsonify({'logs': event_logs[-50:]})  # Return last 50 logs

def add_event_log(message, level='INFO'):
    """Add event to logs"""
    timestamp = datetime.now(timezone('Asia/Bishkek')).strftime('%Y-%m-%d %H:%M:%S')
    event_logs.append({
        'timestamp': timestamp,
        'level': level,
        'message': message
    })
    # Keep only last 1000 logs
    if len(event_logs) > 1000:
        event_logs.pop(0)
    logger.info(f"{level}: {message}")

def log_event(event):
    """Process access control event"""
    cleanup_employees()
    ac_event = event.get("AccessControllerEvent", {}) 
    employeeid = ac_event.get("employeeNoString", "пусто")
    employeeid_str = ac_event.get("employeeNoString")
    
    if employeeid_str is None or employeeid_str == "пусто":
        add_event_log("Ошибка: не получен ID сотрудника", 'ERROR')
        return
    else:
        try:
            employeeid = int(employeeid_str)
        except ValueError:
            add_event_log(f"Ошибка: неверный формат ID сотрудника: {employeeid_str}", 'ERROR')
            return
    
    name = ac_event.get("name", "пусто")
    cardno = ac_event.get("cardNo", "пусто")
    eventState = ac_event.get("subEventType")
    timestr = event.get("dateTime", event.get("Time", "пусто"))
    
    add_event_log(f'Получены данные для сотрудника {name} (ID: {employeeid})', 'INFO')
    
    if checkinside(timestr, name, employeeid):
        add_event_log(f'Сотрудник {name} пришел на работу', 'INFO')
        if checkinbreak(timestr, name, employeeid):
            lunch_break(employeeid)
        if checkincontinue(timestr, name, employeeid):
            start_work(employeeid)
        if send_bitrix24(employeeid):
            add_event_log(f'Успешно отправлено уведомление в Bitrix24 для {name}', 'SUCCESS')
            employees[employeeid] = datetime.now(timezone('Asia/Bishkek')).date()
        else:
            add_event_log(f'Ошибка отправки в Bitrix24 для {name}', 'ERROR')
    elif checkoutside(timestr, name, employeeid):
        add_event_log(f'Сотрудник {name} закончил работу', 'INFO')
        close_work(employeeid)
    
    add_event_log(f"Обработано событие: [{timestr}] | ID: {employeeid} | Имя: {name} | Карта: {cardno} | Статус: {eventState}")

@app.route('/handle-event', methods=['POST'])
def handle_event():
    """Handle webhook events from access control system"""
    add_event_log('Получен webhook запрос', 'INFO')
    
    try:
        if request.is_json:
            data = request.get_json()
            add_event_log('Данные получены в формате JSON', 'DEBUG')
        else:
            if request.form:
                data = request.form.to_dict()
                add_event_log('Данные получены как form-data', 'DEBUG')
            else:
                try:
                    data = xmltodict.parse(request.data.decode("utf-8", errors="ignore"))
                    add_event_log('Данные получены в формате XML', 'DEBUG')
                except:
                    data = {"raw": request.data.decode("utf-8", errors="ignore")}
                    add_event_log('Данные получены в raw формате', 'DEBUG')
        
        if isinstance(data, dict) and "event_log" in data:
            try:
                eventlog = json.loads(data["event_log"])
                log_event(eventlog)
            except json.JSONDecodeError:
                add_event_log(f"Не удалось распарсить event_log как JSON: {data['event_log']}", 'ERROR')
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
                    add_event_log(f"Получены неструктурированные данные: {json.dumps(data, ensure_ascii=False, indent=2)}", 'WARNING')
            else:
                add_event_log(f"Получены raw данные: {data}", 'WARNING')
        
        return "OK", 200
    except Exception as e:
        add_event_log(f"Ошибка при обработке webhook: {str(e)}", 'ERROR')
        return "Error", 500

def checkinside(timestr, name, employeeid):
    """Check if employee is coming to work during work hours"""
    try:
        dt = parser.isoparse(timestr).astimezone(timezone('Asia/Bishkek'))
        status = time_tracking(employeeid)
        add_event_log(f'Проверка прихода на работу для {name}, статус рабочего дня: {status}', 'DEBUG')
        return (9 <= dt.hour < 18) and name not in (None, 'пусто') and status == 'CLOSED' and (employeeid not in employees or employees[employeeid] != dt.date())
    except Exception as e:
        add_event_log(f"Ошибка при проверке времени прихода: {str(e)}", 'ERROR')
        return False

def checkoutside(timestr, name, employeeid):
    """Check if employee is leaving work outside work hours"""
    try:
        dt = parser.isoparse(timestr).astimezone(timezone('Asia/Bishkek'))
        status = time_tracking(employeeid)
        add_event_log(f'Проверка ухода с работы для {name}, статус рабочего дня: {status}', 'DEBUG')
        return ((dt.hour < 9) or (dt.hour >= 18)) and name not in (None, 'пусто') \
            and status == 'OPENED' \
            and (employeeid not in employees or employees[employeeid] != dt.date())
    except Exception as e:
        add_event_log(f"Ошибка при проверке времени ухода: {str(e)}", 'ERROR')
        return False

def checkinbreak(timestr, name, employeeid):
    """Check if employee is going on lunch break"""
    try:
        dt = parser.isoparse(timestr).astimezone(timezone('Asia/Bishkek'))
        status = time_tracking(employeeid)
        add_event_log(f'Проверка обеденного перерыва для {name}, статус рабочего дня: {status}', 'DEBUG')
        return (13 <= dt.hour < 14) and name not in (None, 'пусто') \
               and status == 'OPENED' \
               and (employeeid not in employees or employees[employeeid] != dt.date())
    except Exception as e:
        add_event_log(f"Ошибка при проверке обеденного перерыва: {str(e)}", 'ERROR')
        return False

def checkincontinue(timestr, name, employeeid):
    """Check if employee is continuing work after lunch break"""
    try:
        dt = parser.isoparse(timestr).astimezone(timezone('Asia/Bishkek'))
        status = time_tracking(employeeid)
        add_event_log(f'Проверка продолжения работы после обеда для {name}, статус рабочего дня: {status}', 'DEBUG')
        return (14 <= dt.hour < 15) and name not in (None, 'пусто') \
               and status == 'PAUSED' \
               and (employeeid not in employees or employees[employeeid] != dt.date())
    except Exception as e:
        add_event_log(f"Ошибка при проверке продолжения работы: {str(e)}", 'ERROR')
        return False

def send_bitrix24(employeeid):
    """Send notification to Bitrix24"""
    try:
        add_event_log(f'Отправка уведомления в Bitrix24 для сотрудника {employeeid}', 'INFO')
        user = get_user(employeeid)
        if user == 'Пользователь не найден':
            add_event_log(f'Пользователь {employeeid} не найден в Bitrix24', 'ERROR')
            return False
        if send_message(firstname=user['name'], lastname=user['surname']):
            start_work(employeeid)
            return True
        else:
            return False
    except Exception as e:
        add_event_log(f"Ошибка при отправке в Bitrix24: {str(e)}", 'ERROR')
        return False

def time_tracking(employeeid):
    """Check employee's work day status in Bitrix24"""
    try:
        add_event_log(f'Проверка статуса рабочего дня для сотрудника {employeeid}', 'DEBUG')
        resp = requests.get(f"{api}timeman.status", params={"USER_ID": employeeid}, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        status = data.get('result', {}).get('STATUS')
        add_event_log(f'Статус рабочего дня сотрудника {employeeid}: {status}', 'DEBUG')
        return status
    except requests.exceptions.RequestException as e:
        add_event_log(f"Ошибка при проверке статуса рабочего дня: {str(e)}", 'ERROR')
        return None
    except Exception as e:
        add_event_log(f"Неожиданная ошибка при проверке статуса: {str(e)}", 'ERROR')
        return None

def get_user(employeeid):
    """Get user information from Bitrix24"""
    try:
        resp = requests.get(f"{api}user.get", params={"ID": employeeid}, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if data.get("result"):
            user = data["result"][0]
            return {'name': user.get("NAME", "Неизвестно"), 'surname': user.get("LAST_NAME", "Неизвестно")}
        else:
            return "Пользователь не найден"
    except requests.exceptions.RequestException as e:
        add_event_log(f"Ошибка при получении данных пользователя: {str(e)}", 'ERROR')
        return "Пользователь не найден"
    except Exception as e:
        add_event_log(f"Неожиданная ошибка при получении пользователя: {str(e)}", 'ERROR')
        return "Пользователь не найден"
    
def send_message(firstname, lastname):
    """Send message to Bitrix24 chat"""
    try:
        dt = datetime.now(timezone('Asia/Bishkek'))
        if dt.hour < 9:
            message = f"{firstname} {lastname} на рабочем месте"
        else:
            late_hours = (dt - dt.replace(hour=9, minute=0, second=0, microsecond=0)).seconds // 3600
            late_minutes = ((dt - dt.replace(hour=9, minute=0, second=0, microsecond=0)).seconds % 3600) // 60
            message = f"{firstname} {lastname} опоздал на {late_hours} ч {late_minutes} мин"
        
        resp = requests.post(
            f"{api}im.message.add",
            params={"DIALOG_ID": dialogID, "MESSAGE": message},
            timeout=10
        )
        resp.raise_for_status()
        add_event_log(f'Отправлено сообщение: {message}', 'INFO')
        return resp.status_code == 200
    except requests.exceptions.RequestException as e:
        add_event_log(f"Ошибка при отправке сообщения: {str(e)}", 'ERROR')
        return False
    except Exception as e:
        add_event_log(f"Неожиданная ошибка при отправке сообщения: {str(e)}", 'ERROR')
        return False

def start_work(employeeid):
    """Start work day for employee in Bitrix24"""
    try:
        resp = requests.post(f"{api}timeman.open", params={"USER_ID": employeeid}, timeout=10)
        resp.raise_for_status()
        if resp.status_code == 200:
            add_event_log(f'Успешно начат рабочий день для сотрудника {employeeid}', 'SUCCESS')
            return 'Успешно начат рабочий день'
        add_event_log(f'Не удалось начать рабочий день для сотрудника {employeeid}', 'ERROR')
        return 'Произошла ошибка при запуске рабочего дня'
    except requests.exceptions.RequestException as e:
        add_event_log(f"Ошибка при запуске рабочего дня: {str(e)}", 'ERROR')
        return 'Произошла ошибка при запуске рабочего дня'
    except Exception as e:
        add_event_log(f"Неожиданная ошибка при запуске рабочего дня: {str(e)}", 'ERROR')
        return 'Произошла ошибка при запуске рабочего дня'

def cleanup_employees():
    """Clean up old employee records"""
    try:
        today = datetime.now(timezone('Asia/Bishkek')).date()
        employees_to_remove = [emp_id for emp_id, emp_date in employees.items() if emp_date != today]
        for emp_id in employees_to_remove:
            del employees[emp_id]
        if employees_to_remove:
            add_event_log(f'Очищены записи для {len(employees_to_remove)} сотрудников', 'DEBUG')
    except Exception as e:
        add_event_log(f"Ошибка при очистке записей сотрудников: {str(e)}", 'ERROR')

def close_work(employeeid):
    """Close work day for employee in Bitrix24"""
    try:
        resp = requests.post(f"{api}timeman.close", params={"USER_ID": employeeid}, timeout=10)
        resp.raise_for_status()
        if resp.status_code == 200:
            add_event_log(f"Рабочий день сотрудника {employeeid} успешно закрыт", 'SUCCESS')
            return True
        add_event_log(f"Ошибка при закрытии рабочего дня сотрудника {employeeid}: {resp.text}", 'ERROR')
        return False
    except requests.exceptions.RequestException as e:
        add_event_log(f"Ошибка при закрытии рабочего дня сотрудника {employeeid}: {str(e)}", 'ERROR')
        return False
    except Exception as e:
        add_event_log(f"Неожиданная ошибка при закрытии рабочего дня: {str(e)}", 'ERROR')
        return False

def lunch_break(employeeid):
    """Pause work day for lunch break in Bitrix24"""
    try:
        resp = requests.post(f"{api}timeman.pause", params={"USER_ID": employeeid}, timeout=10)
        resp.raise_for_status()
        if resp.status_code == 200:
            add_event_log(f"Рабочий день сотрудника {employeeid} успешно приостановлен (обед)", 'SUCCESS')
            return True
        add_event_log(f"Ошибка при приостановке рабочего дня сотрудника {employeeid}: {resp.text}", 'ERROR')
        return False
    except requests.exceptions.RequestException as e:
        add_event_log(f"Ошибка при приостановке рабочего дня сотрудника {employeeid}: {str(e)}", 'ERROR')
        return False
    except Exception as e:
        add_event_log(f"Неожиданная ошибка при приостановке рабочего дня: {str(e)}", 'ERROR')
        return False

if __name__ == '__main__':
    add_event_log('Запуск JarvisCheckIN - умной системы контроля доступа', 'INFO')
    # For development, run without SSL
    if os.environ.get('FLASK_ENV') == 'development':
        app.run(host='0.0.0.0', port=5000, debug=True)
    else:
        # For production with SSL
        app.run(host='0.0.0.0', port=5000, ssl_context=('cert.pem', 'key.pem'), debug=False)
