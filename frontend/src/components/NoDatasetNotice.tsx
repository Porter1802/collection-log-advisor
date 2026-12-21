export function NoDatasetNotice() {
  return (
    <p className="empty">
      No sheet data has been loaded yet, so activities cannot be calculated. The first import may
      still be running, or Google could not be reached. Check back shortly.
    </p>
  );
}
