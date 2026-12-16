import Alpine from "alpinejs";

import copyText from "./components/copy_text";
import countrySelect from "./components/country_select";
import dateField from "./components/date_field";
import helpRegion from "./components/help_region";
import legalScrollSpy from "./components/legal_scroll_spy";
import liveValidation from "./components/live_validation";
import itemBlock, { itemEntry } from "./components/item_block";
import logMessageDialog from "./components/log_message_dialog";
import plainFile from "./components/plain_file";
import sideRegion from "./components/side_region";

window.Alpine = Alpine;
Alpine.data("copyText", copyText);
Alpine.data("countrySelect", countrySelect);
Alpine.data("dateField", dateField);
Alpine.data("helpRegion", helpRegion);
Alpine.data("legalScrollSpy", legalScrollSpy);
Alpine.data("itemBlock", itemBlock);
Alpine.data("itemEntry", itemEntry);
Alpine.data("logMessageDialog", logMessageDialog);
Alpine.data("plainFile", plainFile);
Alpine.data("sideRegion", sideRegion);
Alpine.directive("live-validation", liveValidation);
Alpine.start();

/* Messages close button (partials/_messages.html) */
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-dismiss-message]");
  if (btn) btn.closest("[data-message]").remove();
});
