# PizzaOS — complete package

## Windows quick start
1. Stop the old application (Ctrl+C in its terminal).
2. Extract this ZIP into a new folder. Open the extracted `PizzaOS` folder.
3. To keep your existing data, copy `pizza_demo.db` from your old project folder into this new folder (alongside `web_app.py`). Keep the old folder as a backup. Copy only after stopping the old app. If you use a different database or custom configuration, preserve those separately.
4. Double-click `START_WEB.bat`. It installs dependencies and opens Streamlit. If the browser does not open, use http://localhost:8501.
5. For a new demo only, click **Initialize sample restaurant** in the app. Do not initialize sample data in a database containing your real records.

## What changed in this version
- Rebranded interface: **PizzaOS** with a warm red/yellow visual theme and custom logo.
- Cleaner navigation: **Operations, Forecasting, Inventory, Recipes, Suppliers**.
- Recipes combines management tools and a visual recipe map.
- Operations is now the main decision center and no longer shows the always-depressing “without purchases” chart line.
- Operations now highlights projected inventory, safety stock, and suggested receipt dates.
- Forecasting uses more polished trend-line visuals and saved manual interventions continue flowing into Operations.

## Current functionality
The application has five primary workspaces: **Operations**, **Forecasting**, **Inventory**, **Recipes**, and **Suppliers**.

- **Operations** shows daily demand, projected balances with suggested purchases, safety stock, stockout risks, supplier recommendations with order/receipt dates, and CSV export.
- **Forecasting** shows historical sales, baseline forecasts, adjusted forecasts, and manual interventions.
- **Inventory** records receipts, waste, and count adjustments.
- **Recipes** manages menu items, configurations, ingredients, recipes, recipe components, and recipe-to-configuration links.
- **Suppliers** lets a single ingredient have multiple suppliers, each with its own cost, pack size, minimum order quantity, and lead time.

Forecast settings and interventions remain persistent and feed Operations. New forecast tables are created on startup.

## Important limitations
Safety stock is a percentage of average daily ingredient use (not total horizon demand). Supplier selection favors on-time arrival first, then preferred supplier, then lowest purchase cost; if no supplier can arrive on time, the tool suggests the earliest available receipt and flags remaining shortages. This is a **daily greedy planning heuristic**, not a global optimizer.

Lead times are treated as calendar days and receipts are assumed available before daily demand. Dated submitted/confirmed purchase orders are credited; undated orders are flagged. Draft orders are not assumed incoming. Actual lot expiry, modifier mix and inventory transfers are not modeled. Supplier calendars and dollar minimum checks are supported. Negative projections carry unmet demand forward. All recommendations are advisory; nothing is submitted to suppliers.

Do **not** run `run_demo.py` on an existing database because it resets sample data. Keep backups of the database. The application is local; remote access and authentication are not included. Sample data is fictional. Forecasts treat missing historical days as zero and do not include confidence intervals.

## Manual launch
Open PowerShell in this folder and run:
- `py -m pip install -r requirements.txt`
- `py -m streamlit run web_app.py`

## Replenishment update
Operations groups proposed purchases by supplier and delivery date. Supplier delivery schedules, cutoff hours and minimum order dollars are configured in Suppliers > Delivery schedules. Inventory > Ingredient replenishment policies sets safety days, target and maximum coverage, shelf-life planning limit, preferred supplier and periodic-review or min/max mode. Default delivery schedule is Tuesday/Friday, 2 PM local cutoff, zero supplier-wide dollar minimum; default coverage is four days and safety is one day. These are sample assumptions, not verified supplier terms. Orders below supplier minimum remain flagged for review rather than buying unnecessary stock. The purchase recommendations workspace includes action-required rows for unresolved shortages or missing data, without a separate exceptions panel. Dated submitted/confirmed orders can be included via Operations > Expected deliveries. Existing data is preserved by additive tables. Coverage caps limit the planning window, not physical stock or actual expiry; pack sizes and safety stock can exceed them. Min/max replenishes at the projected safety breach; periodic review looks ahead and covers a delivery cycle. All orders are advisory; no automatic submission. Local server time determines cutoff.

## Professional interface update
The Operations workspace opens with a purchasing queue. Filter by supplier or order status, expand an order to see its ingredient lines, and export the displayed recommendations. Purchasing actions remain in that workspace. Planning preferences are collapsed by default. Inventory now has dedicated stock, recording, replenishment settings and history tabs. The local database and planning engine are unchanged.

## Expanded business edition
New workspaces: Purchasing (draft/edit/approve, mark sent/confirmed, partial receiving, order audit and CSV export), Analytics (menu prices, theoretical cost, promotion margin, recorded usage and supplier performance), Locations (isolated branch databases and comparison), Integrations (deduplicated sales CSV import), and Assistant (optional read-only model analysis). No kitchen preparation workspace.

Upgrade: stop the old app, extract into a new folder and copy your existing `pizza_demo.db` beside `web_app.py`. If you have other location files, copy the entire `locations` folder too. New tables are created automatically. Back up all database files before upgrading. Do not run `run_demo.py` on existing data. Launch using `START_WEB.bat`.

For POS imports, use the template with one unique external ID per sale line and local ISO date/time; map to existing configuration codes. Actual stock is independent of theoretical sales usage; record consumption or physical counts consistently, not both for the same depletion. Usage variance requires complete consumption records. Costing uses current lowest quoted ingredient prices, not historical invoice valuation. Demo sales have no recorded revenue; enter menu prices or import real priced sales. Lot expiration dates are recorded at receiving but remaining balances per lot and FEFO are not implemented.

Locations copy the main catalog once into a separate SQLite file. No live shared catalog, transfer workflow, central permissions or remote synchronization. PO submission is manual: export and send externally, then mark sent. Approval checks minimum order value and delivery date, not all supplier constraints. Draft and approved POs are not credited as incoming until marked sent. Partial receipts reduce outstanding quantities in planning. Orders with no expected date are excluded and flagged. Audit entries identify the local operator, not authenticated users.

Assistant: optional environment variable `OPENAI_API_KEY` and `PIZZAOS_MODEL` (default `gpt-4.1-mini`, availability depends on account). With a key, your question and operational summary are sent to the provider and API charges may apply; without one a deterministic briefing is displayed. No API calls were tested. No live POS/supplier connector, authentication, cloud hosting, production security or automatic ordering is included. Local prototype only. Browser and Windows launcher not tested.

## Grouped navigation update
The sidebar separates Daily Operations (Operations, Forecasting, Purchasing, Inventory, Analytics, Locations, Sales imports, Assistant) from Setup & Configuration (Recipes, Suppliers). Integrations is labeled Sales imports because CSV sales ingestion is a recurring task. Location selection remains above both groups. No database or planning logic changes. Preserve pizza_demo.db and the locations folder when upgrading.

## Demo navigation update
Purchasing execution and incoming PO editing are no longer exposed in the interface. Operations retains advisory purchase recommendations and CSV export. Existing PO records remain in the database and dated outstanding orders still affect planning. Earlier descriptions of the Purchasing workspace above refer to prior versions. The shared header now uses native Streamlit title rendering with clearance below the toolbar; planning preferences use an aligned popover.

## Order tracking in Operations
Purchase recommendations are grouped into Placed - on time, Not yet placed and Placed - overdue. Mark as placed records an external order locally and includes its outstanding dated receipts in planning; it never contacts suppliers. The placed sections allow recording partial/full receipts, updating expected delivery and cancelling unreceived orders. Due today is on time; missing dates are included in overdue for review. Overdue receipts are excluded from projected supply until rescheduled. Fully received orders leave the active lists. Public cloud demos still use a shared database unless separately isolated.

## Order management update
Operations now has a status-based order workspace with a single recommendation list sorted by order date, supplier filtering, delivery-due and overdue counts, editable pack quantities and expected dates, optional supplier confirmation references, partial or full receipts, rescheduling, cancellation of outstanding balances, and closed-order history. Recording an external order requires confirmation that it was placed outside PizzaOS. No supplier transmission occurs. An additional reference table is created automatically. Overdue and undated orders are excluded from projected receipts until rescheduled; verify them before ordering replacements. Supplier minimum exceptions require explicit acknowledgment. Demo users still share the same database; this is not a multi-user transactional production deployment.

## Simplified order navigation
Operations > Purchase orders has two primary sections: Not Yet Placed and Placed. Placed contains On Time and Delayed views with counts for the selected supplier. Recording an external order opens Placed > On Time automatically. Delayed includes overdue and undated open orders. Completed and cancelled history remains separate. No changes to planning logic or database schema.

## Inventory reconciliation update
Inventory Stock levels and Operations use the same planning engine and session planning preferences. All forecast consumption, opening balances, dated inbound, suggested receipts and projected ending balances reconcile in ingredient base units. Purchase cards show supplier units alongside base units, with a calculation detail for each recommendation. The safety buffer is based on the next 14 days of demand regardless of the viewing horizon. Recommended receipts are not on-hand stock. Existing databases are unchanged: demo opening balances for most ingredients are ounces (not pounds), and may be very small relative to forecast demand. Sales imports do not deduct physical stock; enter current physical counts. Overdue or undated orders remain excluded from expected receipts until their dates are confirmed. Replenishment remains a heuristic; minimum packs, delivery gaps and shelf-life coverage constraints can leave shortages or excess. Supplier dollar minimums are flagged, not automatically filled. This update does not change the existing order workflow or contact suppliers.
