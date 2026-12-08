import Alpine from "alpinejs";

import countrySelect from "./components/country_select";
import dateField from "./components/date_field";
import helpRegion from "./components/help_region";
import itemBlock, { itemEntry } from "./components/item_block";
import logMessageDialog from "./components/log_message_dialog";
import modificationRequest from "./components/modification_request";
import plainFile from "./components/plain_file";

window.Alpine = Alpine;
Alpine.data("countrySelect", countrySelect);
Alpine.data("dateField", dateField);
Alpine.data("helpRegion", helpRegion);
Alpine.data("itemBlock", itemBlock);
Alpine.data("itemEntry", itemEntry);
Alpine.data("logMessageDialog", logMessageDialog);
Alpine.data("modificationRequest", modificationRequest);
Alpine.data("plainFile", plainFile);
Alpine.start();

/* Messages close button (partials/_messages.html) */
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-dismiss-message]");
  if (btn) btn.closest("[data-message]").remove();
});
