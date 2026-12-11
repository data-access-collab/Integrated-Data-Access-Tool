import Alpine from "alpinejs";

import countrySelect from "./components/country_select";
import dateField from "./components/date_field";
import helpRegion from "./components/help_region";
import legalScrollSpy from "./components/legal_scroll_spy";
import logMessageDialog from "./components/log_message_dialog";
import plainFile from "./components/plain_file";
import toast, { showToast } from "./components/toast";

window.Alpine = Alpine;
Alpine.data("countrySelect", countrySelect);
Alpine.data("dateField", dateField);
Alpine.data("helpRegion", helpRegion);
Alpine.data("legalScrollSpy", legalScrollSpy);
Alpine.data("logMessageDialog", logMessageDialog);
Alpine.data("plainFile", plainFile);
Alpine.data("toast", toast);
// $toast(message, tone = "success") in any Alpine expression (components/toast.js)
Alpine.magic("toast", () => showToast);
Alpine.start();

/* Messages close button (partials/_messages.html) */
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-dismiss-message]");
  if (btn) btn.closest("[data-message]").remove();
});
