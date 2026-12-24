// src/unflincher/static/js/report.js -- streams Life Report generation into #report-stream. Loaded
// only by report.html via {% block scripts %}, after the shared app.js globals are defined.
function initReportPage(doc = document) {
  const trigger = doc.getElementById("run-report");
  trigger?.addEventListener("click", async () => {
    const target = doc.getElementById("report-stream");
    trigger.disabled = true;
    await streamInto("/report/generate", null, target, () => window.location.reload(), () => {
      trigger.disabled = false;
    });
  });
}
if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", () => initReportPage(document));
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = {initReportPage};
}
