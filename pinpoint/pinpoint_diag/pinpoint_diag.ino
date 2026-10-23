/*
 * ============================================================================
 * ДИАГНОСТИЧЕСКИЙ СКЕТЧ ДЛЯ ЭНКОДЕРА И ESP32-S3
 * ============================================================================
 * Этот скетч за 10 секунд покажет точную причину, почему не меняются значения:
 * 1. Залип ли пин в 0 или 1 (проблема питания или подтяжки).
 * 2. Приходят ли вообще импульсы с фазы A и фазы B при вращении вала.
 * 3. Срабатывают ли прерывания.
 * ============================================================================
 */

#include <Arduino.h>

#define PIN_A 4
#define PIN_B 5

volatile unsigned long count_a = 0;
volatile unsigned long count_b = 0;

void IRAM_ATTR isr_a() {
  count_a++;
}

void IRAM_ATTR isr_b() {
  count_b++;
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  pinMode(PIN_A, INPUT_PULLUP);
  pinMode(PIN_B, INPUT_PULLUP);

  attachInterrupt(digitalPinToInterrupt(PIN_A), isr_a, CHANGE);
  attachInterrupt(digitalPinToInterrupt(PIN_B), isr_b, CHANGE);

  Serial.println("\n=======================================================");
  Serial.println("   ESP32-S3 PINPOINT HARDWARE DIAGNOSTICS");
  Serial.println("=======================================================");
  Serial.println("Медленно крутите вал энкодера рукой и смотрите на вывод:");
}

void loop() {
  int raw_a = digitalRead(PIN_A);
  int raw_b = digitalRead(PIN_B);

  noInterrupts();
  unsigned long ca = count_a;
  unsigned long cb = count_b;
  interrupts();

  Serial.print("Логический уровень: A=");
  Serial.print(raw_a);
  Serial.print(" (пин 4), B=");
  Serial.print(raw_b);
  Serial.print(" (пин 5) | Прерываний: A=");
  Serial.print(ca);
  Serial.print(", B=");
  Serial.println(cb);

  delay(200);
}
