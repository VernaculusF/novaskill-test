/**
 * Задача №2 — приёмник для бота: дописывает строку в Google Таблицу.
 *
 * Установка (5 минут):
 * 1. Создать таблицу на https://sheets.new
 * 2. Открыть ТУ ЖЕ таблицу, где лежит «Задание №1»: Расширения → Apps Script. Вставить этот файл вместо содержимого Код.gs.
 * 3. Развернуть → Новое развёртывание → тип «Веб-приложение»
 *    - Запуск от имени: Я
 *    - У кого есть доступ: Все
 * 4. Скопировать URL вида https://script.google.com/macros/s/.../exec
 * 5. Положить его в переменную SHEET_WEBHOOK перед запуском bot.py.
 *
 * Лист «Задача 2» создастся сам, если его ещё нет: с заголовками и закреплённой строкой.
 */

var SHEET_NAME = 'Задача 2'; // ровно как требует задание: новый лист в том же файле
var HEADERS = ['Email', 'Получен', 'Telegram ID', 'Username', 'Имя', 'Chat ID'];

function getSheet_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sheet = ss.getSheetByName(SHEET_NAME);
  if (!sheet) {
    sheet = ss.insertSheet(SHEET_NAME);
  }
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(HEADERS);
    sheet.getRange(1, 1, 1, HEADERS.length).setFontWeight('bold');
    sheet.setFrozenRows(1);
  }
  return sheet;
}

function doPost(e) {
  try {
    var data = JSON.parse(e.postData.contents);
    var email = String(data.email || '').trim().toLowerCase();
    if (!email || email.indexOf('@') < 1) {
      return json_({ ok: false, error: 'bad email' });
    }

    var sheet = getSheet_();
    var known = sheet.getRange(2, 1, Math.max(sheet.getLastRow() - 1, 1), 1).getValues();
    var duplicate = known.some(function (row) {
      return String(row[0]).trim().toLowerCase() === email;
    });
    if (duplicate) {
      return json_({ ok: true, target: 'sheets', duplicate: true, email: email });
    }

    sheet.appendRow([
      email,
      data.received_at || new Date().toISOString(),
      data.telegram_id || '',
      data.username || '',
      data.name || '',
      data.chat_id || ''
    ]);
    return json_({ ok: true, target: 'sheets', duplicate: false, email: email, row: sheet.getLastRow() });
  } catch (err) {
    return json_({ ok: false, error: String(err) });
  }
}

function doGet() {
  return json_({ ok: true, service: 'email-collector', sheet: SHEET_NAME });
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
