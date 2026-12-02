import fs from 'node:fs';
import path from 'node:path';

const OUT_DIR = process.argv[2];
const BASE_URL = process.argv[3] || 'http://127.0.0.1:8000';
const CDP_URL = process.argv[4] || 'http://127.0.0.1:9222';

if (!OUT_DIR) {
  console.error('Usage: node capture_screenshots.mjs <out_dir> [base_url] [cdp_url]');
  process.exit(1);
}
fs.mkdirSync(OUT_DIR, { recursive: true });

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
  }
  async connect() {
    await new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', reject, { once: true });
    });
    this.ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message));
        else resolve(msg.result);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async evalJS(expression) {
    const res = await this.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (res.exceptionDetails) {
      throw new Error(`JS error: ${JSON.stringify(res.exceptionDetails)}`);
    }
    return res.result?.value;
  }
  async screenshot(filename, width = 1440, height = 900) {
    await this.send('Emulation.setDeviceMetricsOverride', {
      width,
      height,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await new Promise((r) => setTimeout(r, 350));
    const { data } = await this.send('Page.captureScreenshot', {
      format: 'png',
      fromSurface: true,
    });
    const outPath = path.join(OUT_DIR, filename);
    fs.writeFileSync(outPath, Buffer.from(data, 'base64'));
    console.log('Captured:', filename);
  }
  close() {
    this.ws.close();
  }
}

async function wait(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function main() {
  const targetsRes = await fetch(`${CDP_URL}/json/list`);
  const targets = await targetsRes.json();
  let pageTarget = targets.find((t) => t.type === 'page');
  if (!pageTarget) {
    const newRes = await fetch(`${CDP_URL}/json/new?${BASE_URL}`, { method: 'PUT' });
    pageTarget = await newRes.json();
  }

  const cdp = new CDPClient(pageTarget.webSocketDebuggerUrl);
  await cdp.connect();
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');

  await cdp.send('Page.navigate', { url: BASE_URL });
  await wait(1500);

  // 1. Home landing
  await cdp.screenshot('01_home_landing.png', 1440, 900);

  // 2. Home menu expanded
  await cdp.evalJS(`document.getElementById('homeMenuBtn')?.click()`);
  await wait(400);
  await cdp.screenshot('02_home_menu_expanded.png', 1440, 900);

  // 3. Camera live attendance
  await cdp.evalJS(`showWorkspacePage('camera')`);
  await wait(1500);
  await cdp.screenshot('03_camera_live_attendance.png', 1440, 900);

  // 4. Student registration
  await cdp.evalJS(`openRegistrationView('student', false)`);
  await wait(800);
  await cdp.screenshot('04_student_registration.png', 1440, 960);

  // 5. Staff sign-in modal
  await cdp.evalJS(`showHome(false); openAuthModal(null, 'admin')`);
  await wait(400);
  await cdp.screenshot('05_staff_login_modal.png', 1440, 900);

  // Log in as Admin via UI form
  await cdp.evalJS(`
    document.getElementById('authRoleSelect').value = 'admin';
    syncAuthModalRoleFields();
    document.getElementById('authEmailInput').value = 'docadmin@classsync.test';
    document.getElementById('authPasswordInput').value = 'DocAdmin#2026';
    document.getElementById('authForm').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
  `);
  await wait(1200);

  // 6. Admin Dashboard / Overview
  await cdp.evalJS(`showWorkspacePage('overview')`);
  await wait(800);
  await cdp.screenshot('06_admin_dashboard_overview.png', 1440, 950);

  // 7. Manual Student Attendance
  await cdp.evalJS(`showWorkspacePage('manual-attendance')`);
  await wait(800);
  await cdp.screenshot('07_manual_student_attendance.png', 1440, 900);

  // 8. Teacher Attendance
  await cdp.evalJS(`showWorkspacePage('teacher-attendance')`);
  await wait(800);
  await cdp.screenshot('08_teacher_attendance.png', 1440, 900);

  // 9. Students Directory
  await cdp.evalJS(`showWorkspacePage('students')`);
  await wait(800);
  await cdp.screenshot('09_students_directory.png', 1440, 900);

  // 10. Teachers Directory
  await cdp.evalJS(`showWorkspacePage('teachers')`);
  await wait(800);
  await cdp.screenshot('10_teachers_directory.png', 1440, 900);

  // 11. Attendance Analytics
  await cdp.evalJS(`showWorkspacePage('analytics')`);
  await wait(900);
  await cdp.screenshot('11_attendance_analytics.png', 1440, 950);

  // 12. Admin Settings
  await cdp.evalJS(`showWorkspacePage('settings')`);
  await wait(600);
  await cdp.screenshot('12_admin_settings.png', 1440, 900);

  cdp.close();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
