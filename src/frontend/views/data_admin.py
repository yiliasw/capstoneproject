"""Data Ingestion, Storage Files, and Admin Backup view."""
import pandas as pd
import streamlit as st

from src.frontend import api_client, components


def _render_datasets_tab() -> None:
    st.subheader("Upload Student CSV")
    uploaded = st.file_uploader("Select a .csv file", type=["csv"])
    if uploaded and st.button("Upload & Ingest", type="primary"):
        with st.spinner("Uploading, validating, and loading into SQLite..."):
            try:
                result = api_client.upload_dataset(
                    uploaded.name, uploaded.getvalue()
                )
                components.clear_api_cache()
            except api_client.APIError as exc:
                st.error(f"Upload failed: {exc}")
                result = None

        if result:
            if result["status"] == "skipped":
                st.info(
                    f"{result.get('message')} "
                    f"(Dataset #{result['dataset_id']}, "
                    f"{result['rows_loaded']:,} rows)"
                )
            else:
                st.success(
                    f"Loaded {result['rows_loaded']:,} rows into "
                    f"Dataset #{result['dataset_id']} "
                    f"({result.get('rows_rejected', 0):,} rejected)."
                )
                reasons = result.get("reject_reasons") or {}
                if reasons:
                    st.markdown("**Rejected Row Breakdown**")
                    st.dataframe(
                        pd.DataFrame(
                            list(reasons.items()),
                            columns=["Reason", "Count"],
                        ),
                        use_container_width=True,
                        hide_index=True,
                    )

    st.divider()
    st.subheader("Loaded Datasets")
    try:
        datasets = components.cached_datasets()
    except api_client.APIError as exc:
        st.error(f"Could not fetch datasets: {exc}")
        return

    if not datasets:
        st.info("No datasets loaded yet.")
        return

    st.dataframe(pd.DataFrame(datasets), use_container_width=True,
                 hide_index=True)

    st.markdown("**Delete a Dataset**")
    del_map = {
        f"#{d['dataset_id']} — {d['filename']} ({d['row_count']:,} rows)":
            d["dataset_id"]
        for d in datasets
    }
    choice = st.selectbox("Dataset to delete", list(del_map.keys()))
    confirm = st.checkbox(
        "Confirm cascading deletion of this dataset and all its students."
    )
    if st.button("Delete Dataset", type="primary", disabled=not confirm):
        try:
            res = api_client.delete_dataset(del_map[choice])
            components.clear_api_cache()
            st.success(res.get("message", "Dataset deleted."))
            st.rerun()
        except api_client.APIError as exc:
            st.error(f"Could not delete dataset: {exc}")


def _render_files_tab() -> None:
    st.subheader("Stored Files (GCS / Local Storage)")
    prefix = st.selectbox("Folder Prefix", ["", "raw/", "backups/"])

    try:
        files = api_client.list_files(prefix=prefix)
    except api_client.APIError as exc:
        st.error(f"Could not list files: {exc}")
        return

    if not files:
        st.info("No stored files found for this prefix.")
        return

    st.dataframe(pd.DataFrame(files), use_container_width=True,
                 hide_index=True)

    selected = st.selectbox("Get download link for file",
                            [f["name"] for f in files])
    if st.button("Generate Download Link"):
        try:
            link = api_client.get_file_url(selected)
            expiry = link.get("expires_in_minutes")
            if expiry:
                st.caption(f"Signed URL expires in {expiry} minutes.")
            st.link_button("Download File", link["url"])
        except api_client.APIError as exc:
            st.error(f"Could not generate download link: {exc}")


def _render_backup_tab() -> None:
    st.subheader("SQLite Database Backup")
    st.write(
        "Creates a consistent snapshot of the SQLite database and stores it "
        "under `backups/` in GCS or local storage."
    )
    if st.button("Run Backup Now", type="primary"):
        with st.spinner("Creating backup..."):
            try:
                backup = api_client.backup_database()
                st.success("Backup completed.")
                st.json(backup)
            except api_client.APIError as exc:
                st.error(f"Backup failed: {exc}")


def render() -> None:
    st.title("Data Management & Admin")
    tab_ds, tab_files, tab_backup = st.tabs(
        ["Datasets & Upload", "Stored Files", "Database Backup"]
    )
    with tab_ds:
        _render_datasets_tab()
    with tab_files:
        _render_files_tab()
    with tab_backup:
        _render_backup_tab()
