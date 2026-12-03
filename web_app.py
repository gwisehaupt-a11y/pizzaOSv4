import streamlit as st
from pizza_os.db import (
    Base,
    engine,
    SessionLocal,
    MenuItem,
    MenuConfiguration,
    Recipe,
    RecipeComponent,
    ConfigurationRecipe,
    Ingredient,
    InventoryTransaction,
    Supplier,
    SupplierIngredient,
)
from pizza_os.ontology import configuration_requirements, explode_recipe
from pizza_os.forecast_ui import render_forecasting
from pizza_os.operations_ui import render_operations
from pizza_os.inventory import inventory_on_hand
from pizza_os.seed import seed
from pizza_os.policy_ui import supplier_policy_ui, ingredient_policy_ui
from pizza_os.business_ui import analytics, integrations, locations, assistant
from pizza_os.locations import names, factory
from pizza_os.ui import inject_branding_css, render_sidebar_brand, render_page_hero

st.set_page_config(page_title='PizzaOS', page_icon='🍕', layout='wide')
inject_branding_css()
Base.metadata.create_all(engine)


def choose(label, objects, key=None):
    by_id = {obj.id: obj for obj in objects}
    selected_id = st.selectbox(
        label, list(by_id),
        format_func=lambda k: by_id[k].name + (f' · {getattr(by_id[k], "code", getattr(by_id[k], "sku", ""))}' if getattr(by_id[k], 'code', getattr(by_id[k], 'sku', '')) else ''),
        key=f'{location}:{key or label}',
        index=0 if objects else None,
    )
    return by_id.get(selected_id)



def save(s, obj=None):
    try:
        if obj is not None:
            s.add(obj)
        s.flush()
        for r in s.query(Recipe).all():
            explode_recipe(r, 1)
        s.commit()
        st.session_state['saved_notice'] = True
        st.rerun()
    except Exception as e:
        s.rollback()
        st.error(str(e))


render_sidebar_brand()
location = st.sidebar.selectbox('Restaurant location', names())
with factory(location)() as s:
    menus = s.query(MenuItem).all()
    configs = s.query(MenuConfiguration).all()
    recipes = s.query(Recipe).all()
    ingredients = s.query(Ingredient).all()
    suppliers = s.query(Supplier).all()

    if not menus and not recipes and not ingredients:
        render_page_hero('PizzaOS', 'A planning and inventory workspace for pizza operators.', 'Welcome')
        st.info('No sample data is loaded yet. Initialize the fictional sample restaurant to explore the app.')
        if st.button('Initialize sample restaurant'):
            s.close()
            seed()
            st.rerun()
        st.stop()

    # A single active page across both navigation groups, using stable string IDs.
    groups = {
        'DAILY OPERATIONS': [('Operations', 'Operations'), ('Forecasting', 'Forecasting'),
                             ('Inventory', 'Inventory'),
                             ('Analytics', 'Analytics'), ('Locations', 'Locations'),
                             ('Integrations', 'Sales imports'), ('Assistant', 'Assistant')],
        'SETUP & CONFIGURATION': [('Recipes', 'Recipes'), ('Suppliers', 'Suppliers')],
    }
    valid_pages = {value for entries in groups.values() for value, _ in entries}
    if st.session_state.get('active_workspace') not in valid_pages:
        st.session_state['active_workspace'] = 'Operations'

    def navigate(value):
        st.session_state['active_workspace'] = value

    for group_index, (heading, entries) in enumerate(groups.items()):
        if group_index:
            st.sidebar.divider()
        st.sidebar.caption(heading)
        for value, label in entries:
            st.sidebar.button(label, key=f'nav_{value}', use_container_width=True,
                              type='primary' if st.session_state['active_workspace'] == value else 'secondary',
                              on_click=navigate, args=(value,))
    page = st.session_state['active_workspace']
    st.sidebar.divider()
    st.sidebar.caption('Data is saved locally per restaurant. Back up the database files.')

    if st.session_state.pop('saved_notice', False): st.success('Changes saved.')

    if page == 'Forecasting':
        render_forecasting(s, configs)

    elif page == 'Operations':
        render_operations(s, ingredients)

    elif page == 'Analytics': analytics(s)
    elif page == 'Locations': locations(s)
    elif page == 'Integrations': integrations(s)
    elif page == 'Assistant': assistant(s)
    elif page == 'Recipes':
        render_page_hero('Recipes', 'Maintain menu items, ingredients, recipes, and recipe relationships — then visualize how they fit together.', 'Recipe manager')
        recipe_view = st.tabs(['Recipe manager', 'Recipe map'])

        with recipe_view[1]:
            config = choose('Menu configuration', configs, key='recipe_map_config')
            if config:
                import json
                lines = ['digraph {', 'rankdir=LR; node [shape=box, style=rounded];']

                def node(k, label):
                    lines.append(f'{k} [label={json.dumps(label)}];')

                def edge(a, b, label):
                    lines.append(f'{a} -> {b} [label={json.dumps(label)}];')

                seen = set()

                def walk(r):
                    if r.id in seen:
                        return
                    seen.add(r.id)
                    node(f'r{r.id}', r.name)
                    for p in r.components:
                        label = f'{p.quantity:g} {p.unit}'
                        if p.ingredient:
                            node(f'i{p.ingredient.id}', p.ingredient.name)
                            edge(f'r{r.id}', f'i{p.ingredient.id}', label)
                        else:
                            walk(p.sub_recipe)
                            edge(f'r{r.id}', f'r{p.sub_recipe.id}', label)

                node('menu', config.menu_item.name)
                node('config', config.name)
                edge('menu', 'config', 'Configuration')
                for link in config.recipe_links:
                    walk(link.recipe)
                    edge('config', f'r{link.recipe.id}', f'{link.role}: {link.quantity_per_item:g}')
                st.graphviz_chart('\n'.join(lines + ['}']))

                qty = st.number_input('Quantity to produce', min_value=1, value=100)
                req = configuration_requirements(config, qty)
                req_rows = [{'Ingredient': i.name, 'Quantity': round(req[i.id], 3), 'Unit': i.base_unit} for i in ingredients if i.id in req]
                st.dataframe(req_rows, use_container_width=True, hide_index=True)

        with recipe_view[0]:
            kind = st.selectbox('What would you like to manage?', ['Menu items', 'Configurations', 'Ingredients', 'Recipes', 'Recipe components', 'Recipes per menu configuration'])
            if kind in ['Menu items', 'Configurations', 'Ingredients', 'Recipes']:
                with st.form('new_object'):
                    name = st.text_input('Name')
                    code = st.text_input('Unique code / SKU')
                    if kind == 'Menu items':
                        category = st.text_input('Category', 'Pizza')
                    if kind == 'Configurations':
                        parent = choose('Parent menu item', menus)
                    if kind == 'Ingredients':
                        unit = st.selectbox('Base unit', ['oz', 'lb', 'g', 'kg', 'each', 'ml', 'l'])
                    if kind == 'Recipes':
                        output = st.number_input('Batch output quantity', min_value=0.001, value=1.0)
                        unit = st.text_input('Output unit', 'serving')
                    if st.form_submit_button('Add record'):
                        if not name.strip() or not code.strip():
                            st.error('Name and code are required.')
                        elif kind == 'Menu items':
                            save(s, MenuItem(name=name, sku=code, category=category))
                        elif kind == 'Configurations' and parent:
                            save(s, MenuConfiguration(name=name, code=code, menu_item=parent))
                        elif kind == 'Ingredients':
                            save(s, Ingredient(name=name, sku=code, base_unit=unit))
                        elif kind == 'Recipes' and unit.strip():
                            save(s, Recipe(name=name, code=code, output_quantity=output, output_unit=unit))
                objects = {'Menu items': menus, 'Configurations': configs, 'Ingredients': ingredients, 'Recipes': recipes}[kind]
                st.dataframe([{'ID': x.id, 'Name': x.name, 'Code': getattr(x, 'code', getattr(x, 'sku', ''))} for x in objects], use_container_width=True, hide_index=True)

            elif kind == 'Recipe components':
                r = choose('Source recipe', recipes)
                if r:
                    st.markdown('#### Existing components')
                    for p in r.components:
                        a, b, c = st.columns([3, 2, 1])
                        a.write(p.ingredient.name if p.ingredient else p.sub_recipe.name)
                        q = b.number_input(p.unit, min_value=0.001, value=float(p.quantity), key=f'q{p.id}')
                        if c.button('Save', key=f's{p.id}'):
                            p.quantity = q
                            save(s)
                        if c.button('Remove', key=f'd{p.id}'):
                            s.delete(p)
                            save(s)
                    st.markdown('#### Add component')
                    typ = st.radio('Target type', ['Ingredient', 'Sub-recipe'], horizontal=True)
                    obj = choose('Target', ingredients if typ == 'Ingredient' else [x for x in recipes if x.id != r.id])
                    if obj:
                        q = st.number_input('Quantity per batch', min_value=0.001, value=1.0)
                        if st.button('Add component'):
                            save(s, RecipeComponent(recipe=r, ingredient=obj if typ == 'Ingredient' else None, sub_recipe=obj if typ == 'Sub-recipe' else None, quantity=q, unit=obj.base_unit if typ == 'Ingredient' else obj.output_unit))

            elif kind == 'Recipes per menu configuration':
                cfg = choose('Configuration', configs)
                if cfg:
                    st.markdown('#### Linked recipes')
                    for link in cfg.recipe_links:
                        a, b = st.columns([4, 1])
                        a.write(f'{link.recipe.name} · {link.role} · {link.quantity_per_item:g}')
                        if b.button('Remove', key=f'link{link.id}'):
                            s.delete(link)
                            save(s)
                    st.markdown('#### Add linked recipe')
                    r = choose('Recipe to link', recipes)
                    role = st.text_input('Role', 'main')
                    q = st.number_input('Recipe outputs per menu item', min_value=0.001, value=1.0)
                    if st.button('Link recipe') and r and role.strip():
                        save(s, ConfigurationRecipe(configuration=cfg, recipe=r, role=role, quantity_per_item=q))
                    st.caption('All linked recipes are additive. Use separate configurations for alternatives.')

    elif page == 'Suppliers':
        render_page_hero('Suppliers', 'Manage supplier records and maintain multiple supplier options per ingredient with pricing and ordering rules.', 'Supplier manager')
        directory, offers, schedules = st.tabs(['Supplier directory', 'Ingredient pricing & terms', 'Delivery schedules'])
        with schedules:
            supplier_policy_ui(s,suppliers)
        with directory:
            with st.form('supplier_create', clear_on_submit=True):
                name = st.text_input('Supplier name')
                email = st.text_input('Contact email (optional)')
                if st.form_submit_button('Add supplier'):
                    if not name.strip():
                        st.error('Supplier name is required.')
                    elif any(x.name.casefold() == name.strip().casefold() for x in suppliers):
                        st.error('A supplier with that name already exists.')
                    else:
                        save(s, Supplier(name=name.strip(), contact_email=email.strip()))
            st.dataframe([
                {'Supplier': x.name, 'Contact email': x.contact_email, 'Ingredients supplied': s.query(SupplierIngredient).filter_by(supplier_id=x.id).count()}
                for x in suppliers
            ], use_container_width=True, hide_index=True)
            selected = choose('Edit supplier', suppliers, key='edit_supplier')
            if selected:
                with st.form(f'edit_supplier_{selected.id}'):
                    name = st.text_input('Supplier name', selected.name)
                    email = st.text_input('Contact email', selected.contact_email or '')
                    if st.form_submit_button('Save supplier details'):
                        if not name.strip():
                            st.error('Supplier name is required.')
                        elif any(x.id != selected.id and x.name.casefold() == name.strip().casefold() for x in suppliers):
                            st.error('Supplier name already exists.')
                        else:
                            selected.name = name.strip()
                            selected.contact_email = email.strip()
                            save(s)

        with offers:
            i = choose('Ingredient', ingredients, key='offer_ingredient')
            if i:
                from pizza_os.units import convert
                links = s.query(SupplierIngredient).filter_by(ingredient_id=i.id).all()
                st.subheader(f'Suppliers for {i.name}')
                st.dataframe([
                    {'Supplier': x.supplier.name, 'Pack size': x.pack_size, 'Pack unit': x.pack_unit, 'Cost per pack ($)': x.unit_cost, 'Minimum packs': x.minimum_packs, 'Minimum order quantity': x.minimum_packs * x.pack_size, 'Lead time (days)': x.lead_time_days}
                    for x in links
                ], use_container_width=True, hide_index=True)
                sup = choose('Add or edit supplier offer', suppliers, key='offer_supplier')
                if sup:
                    link = next((x for x in links if x.supplier_id == sup.id), None)
                    with st.form(f'offer_{i.id}_{sup.id}'):
                        unit = st.text_input('Pack unit (e.g. lb, oz, each)', value=link.pack_unit if link else i.base_unit)
                        pack = st.number_input('Quantity per pack', min_value=0.001, value=float(link.pack_size) if link else 1.0)
                        cost = st.number_input('Cost per pack ($)', min_value=0.0, value=float(link.unit_cost) if link else 0.0, format='%.4f')
                        minimum = st.number_input('Minimum order (packs)', min_value=1, value=int(link.minimum_packs) if link else 1)
                        lead = st.number_input('Lead time (days)', min_value=0, value=int(link.lead_time_days) if link else 1)
                        if st.form_submit_button('Save supplier offer'):
                            try:
                                convert(pack, unit.strip(), i.base_unit)
                            except ValueError as e:
                                st.error(str(e))
                            else:
                                record = link or SupplierIngredient(ingredient=i, supplier=sup)
                                record.pack_size = pack
                                record.pack_unit = unit.strip()
                                record.unit_cost = cost
                                record.lead_time_days = lead
                                record.minimum_packs = minimum
                                save(s, record)
                    if link and st.checkbox('Confirm removal of this ingredient offer', key=f'confirm_{link.id}'):
                        if st.button('Remove supplier offer', key=f'remove_{link.id}'):
                            s.delete(link)
                            save(s)
                else:
                    st.info('Add a supplier in the Supplier directory first.')
            else:
                st.info('Add an ingredient in Recipes first.')

    elif page == 'Inventory':
        render_page_hero('Inventory', 'See current stock levels and record receipts, waste, and physical count adjustments.', 'Inventory manager')
        stock_tab, adjust_tab, policy_tab, history_tab = st.tabs(['Stock levels', 'Record inventory', 'Replenishment settings', 'History'])
        with policy_tab:
            ingredient_policy_ui(s,ingredients,suppliers)
        balances = inventory_on_hand(s)
        with stock_tab:
            search = st.text_input('Search ingredients', placeholder='e.g. mozzarella')
            st.metric('Ingredients tracked', len(ingredients))
            from pizza_os.supply_plan import plan
            from datetime import date
            horizon=st.session_state.get('plan_days',14)
            result=plan(s,date.today(),horizon,st.session_state.get('plan_buffer',1.0),st.session_state.get('plan_target',4))
            st.caption(f'{horizon}-day reconciliation using the same plan as Operations. On hand is actual ledger stock; suggested purchases are not actual inventory.')
            st.dataframe([{'Ingredient': r['Ingredient'],'On hand':r['On hand'],'Placed inbound':r['Dated inbound'],'Suggested receipts':r['Suggested receipts'],'Forecast usage':r['Forecast usage'],'Projected ending':r['Ending stock with purchases'],'Unit':r['Unit']} for r in result['summary'] if search.casefold() in r['Ingredient'].casefold()],use_container_width=True,hide_index=True)
            st.caption('Sales imports update demand history, not physical stock. Record a current physical count to reconcile consumption before relying on recommendations.')
        with adjust_tab:
            i = choose('Ingredient to adjust', ingredients)
            if i:
                event = st.selectbox('What happened?', ['receipt', 'waste', 'count_adjustment'], format_func=lambda x: {'receipt':'Received stock','waste':'Recorded waste','count_adjustment':'Physical inventory count'}[x])
                q = st.number_input(f'{"New physical count" if event=="count_adjustment" else "Quantity"} ({i.base_unit})', min_value=0.0, value=0.0)
                ref = st.text_input('Reason / reference')
                if st.button('Record event'):
                    delta = q if event == 'receipt' else -q if event == 'waste' else q - balances.get(i.id, 0)
                    if not ref.strip():
                        st.error('Enter a reference.')
                    elif balances.get(i.id, 0) + delta < 0:
                        st.error('Insufficient inventory.')
                    else:
                        save(s, InventoryTransaction(ingredient=i, event_type=event, quantity_delta=delta, reference=ref))
                st.caption('For count adjustment, enter the new physical count. Receipts entered here are aggregate ledger entries rather than lot receipts.')
        with history_tab:
            st.subheader('Recent transaction history')
            st.dataframe([
                {'Ingredient': t.ingredient.name, 'Event': t.event_type, 'Change': t.quantity_delta, 'Reference': t.reference, 'Date': t.occurred_at}
                for t in s.query(InventoryTransaction).order_by(InventoryTransaction.id.desc()).limit(100)
            ], use_container_width=True, hide_index=True)
