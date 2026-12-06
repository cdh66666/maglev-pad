// 可编程磁悬浮 v1（排斥式）—— ESP32-S3 + 2×DRV8871 + 3×线性霍尔
// X/Y 两轴各一个 PID：霍尔测悬浮磁铁偏离中心 → 驱动对应一对线圈把它推回中心。
// 上电先自动标定（不放悬浮体）：霍尔零点 + 线圈对霍尔的串扰系数。
// Wi-Fi 热点 "MagLev-Pad"（密码 12345678），浏览器打开 http://192.168.4.1/ 实时看曲线、调 PID、开关灯效。
#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Preferences.h>
#include <Adafruit_NeoPixel.h>

// ---------------- 引脚（见 README 接线表） ----------------
constexpr int PIN_HALL_X = 1;   // ADC1_CH0
constexpr int PIN_HALL_Y = 2;   // ADC1_CH1
constexpr int PIN_HALL_Z = 3;   // ADC1_CH2（检测有没有放悬浮体）
constexpr int PIN_X_IN1 = 4, PIN_X_IN2 = 5;   // DRV8871 #1 → 线圈 X+ 与 X- 反向串联
constexpr int PIN_Y_IN1 = 6, PIN_Y_IN2 = 7;   // DRV8871 #2 → 线圈 Y+ 与 Y- 反向串联
constexpr int PIN_LED = 8;      // WS2812 灯环（悬浮体下方/底座内）
constexpr int PIN_WPT = 9;      // 无线供电发射模块使能（MOSFET），可不接
constexpr int LED_COUNT = 16;

constexpr int PWM_FREQ = 20000, PWM_BITS = 10, PWM_MAX = (1 << PWM_BITS) - 1;
constexpr float LOOP_HZ = 2000.0f;

struct Axis {
  Axis(int h, int a, int b, int c1, int c2) : pinHall(h), in1(a), in2(b), ch1(c1), ch2(c2) {}
  int pinHall, in1, in2, ch1, ch2;
  float zero = 2048, kCross = 0;      // 标定：霍尔零点、线圈串扰（每单位输出引起的读数变化）
  float kp = 1.2f, ki = 0.0f, kd = 0.018f, setpoint = 0;
  float integ = 0, prevErr = 0, dFilt = 0, out = 0, err = 0;
};
Axis ax(PIN_HALL_X, PIN_X_IN1, PIN_X_IN2, 0, 1);
Axis ay(PIN_HALL_Y, PIN_Y_IN1, PIN_Y_IN2, 2, 3);
float zZero = 2048, zThreshold = 120;   // Z 霍尔偏离零点超过阈值 = 放上了悬浮体
bool armed = false, floating = false;
float outLimit = 0.9f;                  // 最大占空比（防线圈过热）
Preferences prefs;
WebServer server(80);
Adafruit_NeoPixel ring(LED_COUNT, PIN_LED, NEO_GRB + NEO_KHZ800);
enum LedMode { LED_BREATH, LED_RAINBOW, LED_OFF } ledMode = LED_BREATH;
float breathBpm = 6.0f;                 // 6 次/分钟呼吸引导（吸 5 s / 呼 5 s）

// 记录给网页画曲线
constexpr int HIST = 200;
float histX[HIST], histY[HIST]; int histI = 0;

float readHall(int pin) {           // 4 次平均，降低 ADC 噪声
  uint32_t s = 0; for (int i = 0; i < 4; i++) s += analogRead(pin); return s / 4.0f;
}

void drive(Axis &a, float u) {      // u ∈ [-1, 1]，正负决定电流方向
  u = constrain(u, -outLimit, outLimit); a.out = u;
  int duty = (int)(fabsf(u) * PWM_MAX);
  // DRV8871：IN1=PWM、IN2=0 正转；IN1=0、IN2=PWM 反转；都 0 = 滑行
  ledcWrite(a.ch1, u > 0 ? duty : 0);
  ledcWrite(a.ch2, u < 0 ? duty : 0);
}

void stopAll() { drive(ax, 0); drive(ay, 0); ax.integ = ay.integ = 0; }

void loadPrefs() {
  prefs.begin("maglev", false);
  for (Axis *a : {&ax, &ay}) {
    String p = a == &ax ? "x" : "y";
    a->kp = prefs.getFloat((p + "kp").c_str(), a->kp);
    a->ki = prefs.getFloat((p + "ki").c_str(), a->ki);
    a->kd = prefs.getFloat((p + "kd").c_str(), a->kd);
    a->zero = prefs.getFloat((p + "z").c_str(), a->zero);
    a->kCross = prefs.getFloat((p + "kc").c_str(), a->kCross);
  }
  zZero = prefs.getFloat("zz", zZero);
}

void savePrefs() {
  for (Axis *a : {&ax, &ay}) {
    String p = a == &ax ? "x" : "y";
    prefs.putFloat((p + "kp").c_str(), a->kp); prefs.putFloat((p + "ki").c_str(), a->ki);
    prefs.putFloat((p + "kd").c_str(), a->kd); prefs.putFloat((p + "z").c_str(), a->zero);
    prefs.putFloat((p + "kc").c_str(), a->kCross);
  }
  prefs.putFloat("zz", zZero);
}

// 标定：底座上什么都不放。测零点，再分别给 ±0.5 输出测线圈对霍尔的串扰。
void calibrate() {
  stopAll(); delay(200);
  float s[3] = {0, 0, 0};
  for (int i = 0; i < 400; i++) { s[0] += readHall(PIN_HALL_X); s[1] += readHall(PIN_HALL_Y); s[2] += readHall(PIN_HALL_Z); delay(2); }
  ax.zero = s[0] / 400; ay.zero = s[1] / 400; zZero = s[2] / 400;
  for (Axis *a : {&ax, &ay}) {
    float plus = 0, minus = 0;
    drive(*a, 0.5f); delay(80); for (int i = 0; i < 100; i++) { plus += readHall(a->pinHall); delay(1); }
    drive(*a, -0.5f); delay(80); for (int i = 0; i < 100; i++) { minus += readHall(a->pinHall); delay(1); }
    drive(*a, 0); a->kCross = (plus - minus) / 100.0f / 1.0f;  // 输出从 -0.5 到 +0.5 的读数差
  }
  savePrefs();
  Serial.printf("calib zero x=%.1f y=%.1f z=%.1f  cross x=%.1f y=%.1f\n", ax.zero, ay.zero, zZero, ax.kCross, ay.kCross);
}

void controlStep(Axis &a, float dt) {
  float raw = readHall(a.pinHall);
  float pos = raw - a.zero - a.kCross * a.out;          // 去掉线圈自身磁场的串扰
  a.err = a.setpoint - pos;
  if (fabsf(a.out) < outLimit) a.integ = constrain(a.integ + a.err * dt, -200.0f, 200.0f);  // 抗积分饱和
  float d = (a.err - a.prevErr) / dt; a.prevErr = a.err;
  a.dFilt += 0.15f * (d - a.dFilt);                      // 微分低通
  drive(a, (a.kp * a.err + a.ki * a.integ + a.kd * a.dFilt) / 400.0f);
}

void controlTask(void *) {
  uint32_t last = micros(), every = (uint32_t)(1e6 / LOOP_HZ);
  for (;;) {
    uint32_t now = micros();
    if (now - last < every) { taskYIELD(); continue; }
    float dt = (now - last) * 1e-6f; last = now;
    float z = fabsf(readHall(PIN_HALL_Z) - zZero);
    floating = z > zThreshold;
    if (armed && floating) { controlStep(ax, dt); controlStep(ay, dt); }
    else stopAll();
    static int dec = 0;
    if (++dec >= 20) { dec = 0; histX[histI] = ax.err; histY[histI] = ay.err; histI = (histI + 1) % HIST; }
  }
}

void ledTask(void *) {
  for (;;) {
    float t = millis() / 1000.0f;
    if (ledMode == LED_BREATH) {
      float ph = 0.5f - 0.5f * cosf(2 * PI * t * breathBpm / 60.0f);   // 0→1→0，吸亮呼暗
      uint8_t b = 20 + (uint8_t)(ph * 200);
      for (int i = 0; i < LED_COUNT; i++) ring.setPixelColor(i, ring.Color(b / 6, b / 2, b));
    } else if (ledMode == LED_RAINBOW) {
      for (int i = 0; i < LED_COUNT; i++) ring.setPixelColor(i, ring.ColorHSV((uint16_t)(t * 8000 + i * 65536 / LED_COUNT), 255, 150));
    } else ring.clear();
    ring.show();
    vTaskDelay(pdMS_TO_TICKS(30));
  }
}

const char PAGE[] PROGMEM = R"HTML(<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>MagLev Pad</title><style>body{font-family:sans-serif;background:#0b1020;color:#e7eefc;margin:16px}input{width:80px}button{margin:4px;padding:6px 12px}
canvas{background:#121a30;border-radius:8px;width:100%;max-width:600px}label{display:inline-block;width:70px}</style></head><body>
<h2>MagLev Pad 调试</h2><div id=st></div>
<canvas id=c width=600 height=200></canvas>
<p>X 轴 <label>Kp</label><input id=xkp> <label>Ki</label><input id=xki> <label>Kd</label><input id=xkd></p>
<p>Y 轴 <label>Kp</label><input id=ykp> <label>Ki</label><input id=yki> <label>Kd</label><input id=ykd></p>
<button onclick=save()>应用并保存</button><button onclick="cmd('arm')">开始悬浮</button><button onclick="cmd('disarm')">停止</button>
<button onclick="cmd('calib')">标定（先拿走悬浮体）</button><button onclick="cmd('led_breath')">呼吸灯</button><button onclick="cmd('led_rainbow')">彩虹</button><button onclick="cmd('led_off')">关灯</button>
<script>
const $=id=>document.getElementById(id);
async function load(){const s=await (await fetch('/state')).json();
$('st').textContent=`悬浮体:${s.floating?'有':'无'}  已启动:${s.armed}  输出 X=${s.ox.toFixed(2)} Y=${s.oy.toFixed(2)}`;
for(const k of ['xkp','xki','xkd','ykp','yki','ykd'])if(document.activeElement!==$(k))$(k).value=s[k];
const c=$('c').getContext('2d');c.clearRect(0,0,600,200);
[['hx','#7cc4ff'],['hy','#ffd36e']].forEach(([k,col])=>{c.strokeStyle=col;c.beginPath();s[k].forEach((v,i)=>{const y=100-v*0.5;i?c.lineTo(i*3,y):c.moveTo(0,y)});c.stroke();});}
async function save(){const q=new URLSearchParams();for(const k of ['xkp','xki','xkd','ykp','yki','ykd'])q.set(k,$(k).value);await fetch('/set?'+q);}
async function cmd(x){await fetch('/cmd?c='+x);}
setInterval(load,200);load();
</script></body></html>)HTML";

void setupWeb() {
  WiFi.softAP("MagLev-Pad", "12345678");
  server.on("/", [] { server.send_P(200, "text/html", PAGE); });
  server.on("/state", [] {
    String s = "{\"floating\":" + String(floating) + ",\"armed\":" + String(armed) + ",\"ox\":" + String(ax.out) + ",\"oy\":" + String(ay.out);
    s += ",\"xkp\":" + String(ax.kp, 4) + ",\"xki\":" + String(ax.ki, 4) + ",\"xkd\":" + String(ax.kd, 4);
    s += ",\"ykp\":" + String(ay.kp, 4) + ",\"yki\":" + String(ay.ki, 4) + ",\"ykd\":" + String(ay.kd, 4);
    s += ",\"hx\":["; for (int i = 0; i < HIST; i++) { s += String(histX[(histI + i) % HIST], 1); if (i < HIST - 1) s += ","; }
    s += "],\"hy\":["; for (int i = 0; i < HIST; i++) { s += String(histY[(histI + i) % HIST], 1); if (i < HIST - 1) s += ","; }
    s += "]}"; server.send(200, "application/json", s);
  });
  server.on("/set", [] {
    ax.kp = server.arg("xkp").toFloat(); ax.ki = server.arg("xki").toFloat(); ax.kd = server.arg("xkd").toFloat();
    ay.kp = server.arg("ykp").toFloat(); ay.ki = server.arg("yki").toFloat(); ay.kd = server.arg("ykd").toFloat();
    savePrefs(); server.send(200, "text/plain", "ok");
  });
  server.on("/cmd", [] {
    String c = server.arg("c");
    if (c == "arm") armed = true; else if (c == "disarm") armed = false;
    else if (c == "calib") { armed = false; calibrate(); }
    else if (c == "led_breath") ledMode = LED_BREATH; else if (c == "led_rainbow") ledMode = LED_RAINBOW; else if (c == "led_off") ledMode = LED_OFF;
    server.send(200, "text/plain", "ok");
  });
  server.begin();
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);
  ledcSetup(ax.ch1, PWM_FREQ, PWM_BITS); ledcAttachPin(ax.in1, ax.ch1);
  ledcSetup(ax.ch2, PWM_FREQ, PWM_BITS); ledcAttachPin(ax.in2, ax.ch2);
  ledcSetup(ay.ch1, PWM_FREQ, PWM_BITS); ledcAttachPin(ay.in1, ay.ch1);
  ledcSetup(ay.ch2, PWM_FREQ, PWM_BITS); ledcAttachPin(ay.in2, ay.ch2);
  pinMode(PIN_WPT, OUTPUT); digitalWrite(PIN_WPT, HIGH);
  ring.begin(); ring.setBrightness(120);
  loadPrefs();
  if (ax.kCross == 0 && ay.kCross == 0) calibrate();   // 首次上电自动标定（底座上别放东西）
  setupWeb();
  armed = true;
  xTaskCreatePinnedToCore(controlTask, "ctl", 4096, nullptr, 5, nullptr, 1);   // 控制环独占核 1
  xTaskCreatePinnedToCore(ledTask, "led", 3072, nullptr, 1, nullptr, 0);
}

void loop() { server.handleClient(); delay(2); }
