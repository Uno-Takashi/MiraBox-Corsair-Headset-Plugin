// Property inspector for the Corsair Headset Plugin.
// Binds every <select data-setting="name" data-default="value"> to the action's settings:
// a change is saved at once (setSettings), and the plugin redraws the key or knob.
// The "device" and "output" selects are filled from the plugin:
//   sendToPlugin {"request": "listDevices"} -> sendToPropertyInspector {"devices": [{"id", "name"}]}
//   sendToPlugin {"request": "listOutputs"} -> sendToPropertyInspector {"outputs": [{"id", "name", "default",
//                                              "headset"}], "error": null or why}
"use strict";

let socket = null;
let piUUID = null;
let actionUUID = null;
let settings = {};
let devices = null; // null until the plugin answered
let outputs = null;

function option(select, value, text) {
  const o = document.createElement("option");
  o.value = value;
  o.textContent = text;
  select.appendChild(o);
}

// A select with fixed first options, the listed items, and the saved value kept when it is not listed.
function fillList(name, fixed, items, label) {
  const select = document.querySelector(`select[data-setting='${name}']`);
  if (!select) return;
  const saved = settings[name] || "";
  select.textContent = "";
  fixed.forEach(([value, text]) => option(select, value, text));
  (items || []).forEach((item) => option(select, item.id, label(item)));
  const known = fixed.some(([value]) => value === saved) || (items || []).some((item) => item.id === saved);
  if (saved && !known) {
    option(select, saved, items === null ? "Saved choice" : "Saved choice (not connected)");
  }
}

function outputLabel(o) {
  const marks = [o.headset ? "headset" : "", o.default ? "default" : ""].filter(Boolean).join(", ");
  return marks ? `${o.name} (${marks})` : o.name;
}

function fill() {
  fillList("device", [["", "First device found"]], devices, (d) => d.name);
  fillList(
    "output",
    [
      ["", "Headset (automatic)"],
      ["default", "Default output device"],
    ],
    outputs,
    outputLabel,
  );
  document.querySelectorAll("[data-setting]").forEach((el) => {
    const value = settings[el.dataset.setting];
    el.value = value === undefined || value === "" ? el.dataset.default : value;
  });
}

function send(message) {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

function save(el) {
  settings[el.dataset.setting] = el.value;
  send({ event: "setSettings", context: piUUID, payload: settings });
}

function requestLists() {
  send({ event: "sendToPlugin", action: actionUUID, context: piUUID, payload: { request: "listDevices" } });
  send({ event: "sendToPlugin", action: actionUUID, context: piUUID, payload: { request: "listOutputs" } });
}

// Stream Dock calls this when the property inspector opens.
// eslint-disable-next-line no-unused-vars
function connectElgatoStreamDeckSocket(port, uuid, registerEvent, appInfo, actionInfo) {
  piUUID = uuid;
  try {
    const info = JSON.parse(actionInfo);
    actionUUID = info.action;
    settings = info.payload.settings || {};
  } catch (e) {
    settings = {};
  }
  fill();
  socket = new WebSocket("ws://127.0.0.1:" + port);
  socket.onopen = () => {
    send({ event: registerEvent, uuid: uuid });
    send({ event: "getSettings", context: uuid });
    requestLists();
  };
  socket.onmessage = (message) => {
    const data = JSON.parse(message.data);
    const payload = data.payload || {};
    if (data.event === "didReceiveSettings") {
      settings = payload.settings || {};
      fill();
    } else if (data.event === "sendToPropertyInspector") {
      if (Array.isArray(payload.devices)) devices = payload.devices;
      if (Array.isArray(payload.outputs)) outputs = payload.outputs;
      fill();
    }
  };
}

document.addEventListener("change", (event) => {
  if (event.target.dataset && event.target.dataset.setting) {
    save(event.target);
    if (event.target.dataset.setting === "device") requestLists(); // "Headset (automatic)" follows the device
  }
});

document.addEventListener("click", (event) => {
  if (event.target.id === "rescan") requestLists();
});
