# WooCommerce inventory lab

This lab runs WordPress and MariaDB alongside the existing COODE portal. The shop uses its own Docker project and storage. The existing `demo_stores/` fixtures and C35 results remain separate. A lab reading displays the installed PHP, WordPress and WooCommerce versions and the active plugins. COODE also saves an evaluation and a PDF for a fictional notice. Treat the result as a demonstration, not as a real security advisory.

## Start the local shop

From the backend repository in PowerShell:

```powershell
if (-not (Test-Path -LiteralPath 'woocommerce_lab/.env')) {
    "LAB_DB_PASSWORD=$([guid]::NewGuid().ToString('N'))" |
        Set-Content -LiteralPath 'woocommerce_lab/.env' -Encoding ascii
}
docker compose --env-file woocommerce_lab/.env -f woocommerce_lab/compose.yaml up -d --wait
```

1. Open `http://127.0.0.1:8082/` and create a local WordPress administrator. Use test data only.
2. In **Plugins → Add New**, install and activate WooCommerce. Store setup can be left without real payment or customer data. In **Settings → Permalinks**, choose **Post name** and save.
3. Open the WordPress lab user's profile. Under **Application Passwords**, create a credential named `COODE lab` and copy it. The script uses the WordPress username and this revocable credential. Use it only with this loopback lab.
4. Follow the [main README](../README.md#start-the-services) to start Keycloak, migrate the portal database and launch FastAPI and Astro. Use a frontend revision that includes the WooCommerce panel. Run `.\.venv\Scripts\python.exe -m alembic current` with the same `COODE_DATABASE_URL` as FastAPI. The lab expects `c3a1e5db8472 (head)`.

## Connect and send a reading

1. Sign in to `http://localhost:4321/portal/` as a company owner. Go to **Tiendas → Seguridad de tiendas**. Add a new store, select **Fuente autorizada mediante clave**, confirm authorization and record the store ID and the one-time COODE key that appear. The number must come from your own portal database.
2. From the backend repository run `.\.venv\Scripts\python.exe woocommerce_lab/send_inventory.py 123`, replacing `123` with the store ID. Enter the lab WordPress username, its application password, and the COODE inventory key at the prompts.
3. Open the same store in COODE and select **Actualizar estado**. **Inventario de WooCommerce** shows the versions and active plugins observed, with the observation time.

The script reads WooCommerce's [System Status API](https://developer.woocommerce.com/docs/apis/rest-api/v3/system-status/) and sends only an allowlist of fields. The credentials are used for the current run, and the full system report stays out of the COODE request. The API uses the store's existing source authorization. [WordPress application passwords](https://developer.wordpress.org/advanced-administration/security/application-passwords/) are enabled in this local environment. Keep the generated database password in the ignored `.env` file so that the persisted MariaDB user still matches it after a restart.

To confirm a second reading, activate a test plugin in WordPress, run the sender again and refresh the store. To stop the lab while preserving its data, run `docker compose --env-file woocommerce_lab/.env -f woocommerce_lab/compose.yaml down`.

## Monitor changes and view the report

After applying the latest Alembic migration and restarting FastAPI, run the command below with the same store identifier and enter the credentials once.

```powershell
.\.venv\Scripts\python.exe woocommerce_lab/send_inventory.py 123 --watch --interval 60
```

Keep the terminal open. The collector checks the shop every 60 seconds and sends a reading when the inventory changes or after 15 minutes without a new reading. A temporary delivery failure retries with the same event ID. Press Ctrl+C to stop. The first reading after the migration generates a report even if an earlier reading is already stored.

In **Tiendas**, open the connected store and look under **Resultado de la revisión** for **Abrir informe de la tienda (PDF)**. The fictional notice `COODE-LAB-WOO-001`, revision 1, uses a lab-only threshold of WooCommerce 11.4.2. The report shows the observed versions, the simulated decision and a chart of plugin changes when a previous reading is available. Open **Informes anteriores de la tienda** to compare saved PDFs.

### Reproduce the change before a demo

1. For a short demo use `--watch --interval 15`. Wait for `Inventory recorded` and open the store's first report.
2. Activate or deactivate an additional lab plugin in WordPress, keeping WooCommerce active. Leave the collector running. Wait for the next `Inventory recorded`.
3. Check that the portal displays the new observation time and plugin inventory. If needed, select **Actualizar estado**. The new PDF should show the change under **Añadidos** or **Ya no activos**. Opening the first report again should show its original inventory.
4. Use the [synthetic case A](../demo_stores/README.md) or the matching scenario in **Tiendas** to show a verified closure and both PDFs. The lab trial decision depends on the WooCommerce version; changing a different plugin only changes the inventory comparison.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| HTTP 401 from port 8082 | Check the WordPress username and the active WordPress application password. Use the application password generated in the lab user's profile. |
| HTTP 401 from port 8766 | Check the store's source key, the store ID and whether that source was revoked. |
| HTTP 500 from port 8766 | Check the FastAPI log and run `alembic current` with the same `COODE_DATABASE_URL` configured in PyCharm or Uvicorn. Apply pending migrations on that database, then retry. |
| Store or report missing | Verify that both terminals use the intended portal database and both repositories are running revisions that include the WooCommerce UI and API. Check that the user belongs to the same company as the store. |
