package org.riffboot.controllercheck;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.hardware.input.InputManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

public final class MainActivity extends Activity implements InputManager.InputDeviceListener {
    private static final int CREATE_REPORT = 1;
    private static final int MAX_DEVICES = 16;
    private static final int MAX_RANGES = 96;
    private static final int MAX_KEY_EVENTS = 160;
    private static final int MAX_MOTION_EVENTS = 80;
    private static final int MAX_LINE_LENGTH = 360;
    private static final int MAX_DEVICE_TEXT = 120;
    private static final int MAX_REPORT_BYTES = 128 * 1024;
    private static final String STATE_PENDING_REPORT = "pendingReport";
    private static final String REPORT_TRUNCATED = "\n[report truncated at 128 KiB]\n";

    private final ArrayDeque<String> keyEvents = new ArrayDeque<>();
    private final ArrayDeque<String> motionEvents = new ArrayDeque<>();
    private final Map<String, Float> axisValues = new HashMap<>();
    private InputManager inputManager;
    private TextView deviceText;
    private TextView eventText;
    private TextView statusText;
    private Button startButton;
    private Button stopButton;
    private ScrollView eventScroll;
    private boolean testing;
    private long testStartTime;
    private String pendingReport;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        inputManager = (InputManager) getSystemService(Context.INPUT_SERVICE);
        if (state != null) pendingReport = state.getString(STATE_PENDING_REPORT);
        setContentView(buildContent());
        refreshDevices();
        setTesting(false);
    }

    @Override
    protected void onResume() {
        super.onResume();
        inputManager.registerInputDeviceListener(this, null);
        refreshDevices();
    }

    @Override
    protected void onPause() {
        inputManager.unregisterInputDeviceListener(this);
        if (testing) stopTest();
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (pendingReport != null) state.putString(STATE_PENDING_REPORT, pendingReport);
    }

    private View buildContent() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(24), dp(16), dp(24), dp(16));

        TextView title = text("RiffBoot Controller Check", 24);
        root.addView(title, matchWrap());
        root.addView(text("Keep the guitar on PC platform / mode dial 8. Start the test, then press: "
                + "Green, Red, Yellow, Blue, Orange; strum up/down; Start; Back; D-pad; "
                + "whammy; tilt. The report records observed Android codes only.", 15), matchWrap());

        statusText = text("", 15);
        root.addView(statusText, matchWrap());

        LinearLayout buttons = new LinearLayout(this);
        buttons.setOrientation(LinearLayout.HORIZONTAL);
        startButton = button("Begin input test", v -> startTest());
        stopButton = button("Stop", v -> stopTest());
        buttons.addView(startButton);
        buttons.addView(stopButton);
        buttons.addView(button("Clear", v -> clearEvents()));
        buttons.addView(button("Save report", v -> saveReport()));
        buttons.addView(button("Close", v -> finish()));
        root.addView(buttons, matchWrap());

        LinearLayout columns = new LinearLayout(this);
        columns.setOrientation(LinearLayout.HORIZONTAL);

        LinearLayout deviceColumn = new LinearLayout(this);
        deviceColumn.setOrientation(LinearLayout.VERTICAL);
        deviceColumn.addView(text("Connected input devices and ranges", 18), matchWrap());
        deviceText = text("", 13);
        deviceText.setTextIsSelectable(true);
        ScrollView deviceScroll = new ScrollView(this);
        deviceScroll.addView(deviceText);
        deviceColumn.addView(deviceScroll, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        columns.addView(deviceColumn, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.MATCH_PARENT, 1));

        LinearLayout eventColumn = new LinearLayout(this);
        eventColumn.setOrientation(LinearLayout.VERTICAL);
        eventColumn.setPadding(dp(20), 0, 0, 0);
        eventColumn.addView(text("Observed events", 18), matchWrap());
        eventText = text(eventLog(), 13);
        eventText.setTextIsSelectable(true);
        eventScroll = new ScrollView(this);
        eventScroll.addView(eventText);
        eventColumn.addView(eventScroll, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        columns.addView(eventColumn, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.MATCH_PARENT, 1));

        root.addView(columns, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        return root;
    }

    private void startTest() {
        testing = true;
        testStartTime = SystemClock.uptimeMillis();
        axisValues.clear();
        addKeyEvent("--- input test started ---");
        setTesting(true);
    }

    private void stopTest() {
        if (!testing) return;
        testing = false;
        addKeyEvent("--- input test stopped ---");
        setTesting(false);
    }

    private void setTesting(boolean active) {
        statusText.setText(active
                ? "Testing: controller input is captured by this screen. Use Stop or a USB keyboard Escape/Back to leave."
                : "Stopped: controller input is not being captured.");
        startButton.setEnabled(!active);
        stopButton.setEnabled(active);
    }

    private void clearEvents() {
        keyEvents.clear();
        motionEvents.clear();
        axisValues.clear();
        eventText.setText(eventLog());
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (!testing || isVirtual(event.getDeviceId())) return super.dispatchKeyEvent(event);
        int source = event.getSource();
        boolean keyboardOnly = hasSource(source, InputDevice.SOURCE_KEYBOARD)
                && !hasSource(source, InputDevice.SOURCE_GAMEPAD)
                && !hasSource(source, InputDevice.SOURCE_JOYSTICK);
        if (keyboardOnly && (event.getKeyCode() == KeyEvent.KEYCODE_ESCAPE
                || event.getKeyCode() == KeyEvent.KEYCODE_BACK)) {
            stopTest();
            finish();
            return true;
        }
        String action = event.getAction() == KeyEvent.ACTION_DOWN ? "DOWN"
                : event.getAction() == KeyEvent.ACTION_UP ? "UP" : "ACTION_" + event.getAction();
        addKeyEvent(time(event.getEventTime()) + " key " + action
                + " device=" + deviceName(event.getDeviceId())
                + " source=" + hex(source)
                + " keyCode=" + KeyEvent.keyCodeToString(event.getKeyCode())
                + "(" + event.getKeyCode() + ") scanCode=" + event.getScanCode()
                + (event.getRepeatCount() == 0 ? "" : " repeat=" + event.getRepeatCount()));
        if (isControllerSource(source)) return true;
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {
        if (!testing || isVirtual(event.getDeviceId()) || !isControllerSource(event.getSource())) {
            return super.dispatchGenericMotionEvent(event);
        }
        InputDevice device = event.getDevice();
        List<String> changed = new ArrayList<>();
        if (device != null) {
            for (InputDevice.MotionRange range : device.getMotionRanges()) {
                if (!hasSource(event.getSource(), range.getSource())) continue;
                int axis = range.getAxis();
                float value = event.getAxisValue(axis);
                String key = event.getDeviceId() + ":" + axis;
                Float previous = axisValues.put(key, value);
                if (previous == null || Math.abs(previous - value) > 0.0001f) {
                    changed.add(MotionEvent.axisToString(axis) + "="
                            + String.format(Locale.US, "%.4f", value));
                }
            }
        }
        if (!changed.isEmpty()) {
            addMotionEvent(time(event.getEventTime()) + " motion action=" + event.getAction()
                    + " device=" + deviceName(event.getDeviceId())
                    + " source=" + hex(event.getSource()) + " " + String.join(" ", changed));
        }
        return true;
    }

    private void refreshDevices() {
        StringBuilder out = new StringBuilder();
        int deviceCount = 0;
        int rangeCount = 0;
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice device = InputDevice.getDevice(id);
            if (device == null || device.isVirtual()) continue;
            if (deviceCount++ >= MAX_DEVICES) {
                out.append("\n[additional input devices omitted]\n");
                break;
            }
            out.append(bounded(device.getName(), MAX_DEVICE_TEXT)).append("\n  id=").append(id)
                    .append(" vid=").append(String.format(Locale.US, "%04x", device.getVendorId()))
                    .append(" pid=").append(String.format(Locale.US, "%04x", device.getProductId()))
                    .append(" sources=").append(hex(device.getSources()))
                    .append("\n  descriptor=")
                    .append(bounded(device.getDescriptor(), MAX_DEVICE_TEXT)).append('\n');
            for (InputDevice.MotionRange range : device.getMotionRanges()) {
                if (rangeCount++ >= MAX_RANGES) {
                    out.append("  [additional motion ranges omitted]\n");
                    break;
                }
                out.append("  ").append(MotionEvent.axisToString(range.getAxis()))
                        .append(" source=").append(hex(range.getSource()))
                        .append(" min=").append(number(range.getMin()))
                        .append(" max=").append(number(range.getMax()))
                        .append(" flat=").append(number(range.getFlat())).append('\n');
            }
            out.append('\n');
        }
        if (deviceCount == 0) out.append("No non-virtual input device is visible.");
        deviceText.setText(out);
    }

    private void saveReport() {
        if (testing) stopTest();
        pendingReport = buildReport();
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("text/plain");
        intent.putExtra(Intent.EXTRA_TITLE, "riffboot-controller-report.txt");
        try {
            startActivityForResult(intent, CREATE_REPORT);
        } catch (ActivityNotFoundException | SecurityException e) {
            pendingReport = null;
            Toast.makeText(this, "No document picker is available: " + safeMessage(e),
                    Toast.LENGTH_LONG).show();
        } catch (RuntimeException e) {
            pendingReport = null;
            Toast.makeText(this, "Could not open document picker: " + safeMessage(e),
                    Toast.LENGTH_LONG).show();
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != CREATE_REPORT) return;
        if (resultCode != RESULT_OK || data == null) {
            pendingReport = null;
            return;
        }
        Uri uri = data.getData();
        if (uri == null || pendingReport == null) {
            pendingReport = null;
            Toast.makeText(this, "No frozen report is available to save.", Toast.LENGTH_LONG).show();
            return;
        }
        byte[] report = pendingReport.getBytes(StandardCharsets.UTF_8);
        try (OutputStream output = getContentResolver().openOutputStream(uri, "w")) {
            if (output == null) throw new IOException("document provider returned no output stream");
            output.write(report);
            Toast.makeText(this, "Report saved.", Toast.LENGTH_SHORT).show();
        } catch (IOException | RuntimeException e) {
            Toast.makeText(this, "Could not save report: " + safeMessage(e), Toast.LENGTH_LONG).show();
        } finally {
            pendingReport = null;
        }
    }

    private String buildReport() {
        String report = "RiffBoot Controller Check\n"
                + "Created: " + new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssZ", Locale.US).format(new Date()) + "\n"
                + "Build device: " + Build.DEVICE + "\n"
                + "Android: " + Build.VERSION.RELEASE + " (SDK " + Build.VERSION.SDK_INT + ")\n"
                + "Build fingerprint: " + Build.FINGERPRINT + "\n"
                + "Kernel: " + System.getProperty("os.version", "unknown") + "\n"
                + "Requested setup: PC platform / mode dial 8\n\n"
                + "Connected input devices and ranges\n" + deviceText.getText() + "\n\n"
                + "Observed events\n" + eventLog();
        return truncateUtf8(report, MAX_REPORT_BYTES, REPORT_TRUNCATED);
    }

    private void addKeyEvent(String line) {
        addEvent(keyEvents, MAX_KEY_EVENTS, line);
    }

    private void addMotionEvent(String line) {
        addEvent(motionEvents, MAX_MOTION_EVENTS, line);
    }

    private void addEvent(ArrayDeque<String> target, int limit, String line) {
        if (line.length() > MAX_LINE_LENGTH) line = line.substring(0, MAX_LINE_LENGTH) + " [truncated]";
        while (target.size() >= limit) target.removeFirst();
        target.addLast(line);
        eventText.setText(eventLog());
        eventScroll.post(() -> eventScroll.fullScroll(View.FOCUS_DOWN));
    }

    private String eventLog() {
        String keys = keyEvents.isEmpty() ? "No key events recorded." : String.join("\n", keyEvents);
        String motion = motionEvents.isEmpty()
                ? "No motion events recorded." : String.join("\n", motionEvents);
        return "Key events (newest " + MAX_KEY_EVENTS + " retained; older events are discarded)\n"
                + keys + "\n\nMotion events (newest " + MAX_MOTION_EVENTS
                + " retained; older events are discarded)\n" + motion;
    }

    private boolean isVirtual(int deviceId) {
        InputDevice device = InputDevice.getDevice(deviceId);
        return device == null || device.isVirtual();
    }

    private static boolean isControllerSource(int sources) {
        return hasSource(sources, InputDevice.SOURCE_GAMEPAD)
                || hasSource(sources, InputDevice.SOURCE_JOYSTICK)
                || hasSource(sources, InputDevice.SOURCE_DPAD);
    }

    private static boolean hasSource(int sources, int source) {
        return (sources & source) == source;
    }

    private String deviceName(int id) {
        InputDevice device = InputDevice.getDevice(id);
        return device == null ? Integer.toString(id)
                : bounded(device.getName(), MAX_DEVICE_TEXT) + "#" + id;
    }

    private String time(long eventTime) {
        return "+" + Math.max(0, eventTime - testStartTime) + "ms";
    }

    private static String number(float value) {
        return String.format(Locale.US, "%.4f", value);
    }

    private static String hex(int value) {
        return String.format(Locale.US, "0x%08x", value);
    }

    private static String safeMessage(Throwable error) {
        String message = error.getMessage();
        return message == null || message.isEmpty() ? error.getClass().getSimpleName() : message;
    }

    private static String bounded(String value, int maxCharacters) {
        if (value == null) return "unknown";
        return value.length() <= maxCharacters ? value
                : value.substring(0, maxCharacters) + " [truncated]";
    }

    private static String truncateUtf8(String value, int maxBytes, String footer) {
        if (value.getBytes(StandardCharsets.UTF_8).length <= maxBytes) return value;
        int budget = maxBytes - footer.getBytes(StandardCharsets.UTF_8).length;
        StringBuilder result = new StringBuilder();
        int bytes = 0;
        for (int index = 0; index < value.length();) {
            int codePoint = value.codePointAt(index);
            int width = codePoint <= 0x7f ? 1 : codePoint <= 0x7ff ? 2
                    : codePoint <= 0xffff ? 3 : 4;
            if (bytes + width > budget) break;
            result.appendCodePoint(codePoint);
            bytes += width;
            index += Character.charCount(codePoint);
        }
        return result.append(footer).toString();
    }

    private TextView text(String value, float size) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setPadding(0, dp(4), 0, dp(4));
        return view;
    }

    private Button button(String label, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(label);
        button.setOnClickListener(listener);
        return button;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private static LinearLayout.LayoutParams matchWrap() {
        return new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
    }

    @Override public void onInputDeviceAdded(int deviceId) { refreshDevices(); }
    @Override public void onInputDeviceRemoved(int deviceId) { refreshDevices(); }
    @Override public void onInputDeviceChanged(int deviceId) { refreshDevices(); }
}
