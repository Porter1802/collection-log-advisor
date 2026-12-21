// Fallback only: the backend exposes the configured sheet id in /api/dataset.
export const SHEET_ID = "1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE";
export const sheetUrl = (id: string | undefined) =>
  `https://docs.google.com/spreadsheets/d/${id || SHEET_ID}`;
export const STALE_DAYS = 7;
export const MAX_RSN_LENGTH = 12;
export const DATASET_POLL_MS = 5000;
