"""Replay saved acceptance decisions and source-derived property interpretation."""

from replay_runtime import CODE, cached, copy, query
from restore_parts import compare_cache, completed, done
from restore_reported import compare


def main():
    """Run this reconstruction component against the configured target."""

    def load_bindings(name, table, fields):
        """Load the saved binding schema into the private reconstruction workspace."""
        query(
            "CREATE UNLOGGED TABLE IF NOT EXISTS trial."
            + name
            + "("
            + ",".join((k + " " + t for k, t in fields))
            + ");TRUNCATE trial."
            + name
        )
        copy(
            "trial." + name,
            [k for k, t in fields],
            ([b[k] for k, t in fields] for b in cached(name)),
            "staging_" + name,
        )

    def result(name, table, keys):
        """Record a successful full-row comparison for one component."""
        done(name, compare_cache(name, table, keys))

    if not completed("observation_decisions"):
        load_bindings(
            "observation_decisions",
            "",
            [
                (k, t)
                for k, t in [
                    ("observation_id", "bigint"),
                    ("action", "text"),
                    ("canonical_observation_id", "bigint"),
                    ("rule_id", "text"),
                ]
            ],
        )
        query(
            (
                "INSERT INTO mofs_clean.observation_decisions\n SELECT "
                "b.*,CASE WHEN b.action='exclude' THEN "
                "jsonb_build_object('value',o.value,'unit',o.unit,'field"
                "',o.field,'record_id',r.id,'void_fraction',r.payload_js"
                "on::jsonb->>(h.pos::int-1))\n ELSE "
                "jsonb_build_object('copied_record_id',o.record_id,'sour"
                "ce_pair','top_MOFs_screening_data.csv -> "
                "all_MOFs_screening_data.csv') END\n FROM "
                "trial.observation_decisions b JOIN mofs.observations o "
                "USING(observation_id)\n JOIN mofs.records r ON "
                "r.id=o.record_id JOIN mofs.source_tables t ON "
                "t.id=r.table_id\n LEFT JOIN LATERAL "
                "jsonb_array_elements_text(CASE WHEN "
                "jsonb_typeof(t.headers_json::jsonb)='array' THEN "
                "t.headers_json::jsonb ELSE '[]'::jsonb END) WITH "
                "ORDINALITY h(field,pos) ON h.field='void_fraction';"
            )
        )
        result(
            "observation_decisions",
            "mofs_clean.observation_decisions",
            ["observation_id"],
        )
    if not completed("arc_membership"):
        load_bindings(
            "arc_membership",
            "",
            [
                ("entity_id", "text"),
                ("record_id", "bigint"),
                ("source_ordinal", "bigint"),
                ("framework_id", "bigint"),
            ],
        )
        query(
            (
                "INSERT INTO mofs_clean.arc_membership SELECT "
                "b.*,(r.payload_json::jsonb->>(h.pos::int-1))::boolean,r"
                ".payload_json::jsonb->>(db.pos::int-1),'geometric_prope"
                "rties.csv:ARC-MOF'\n FROM trial.arc_membership b JOIN "
                "mofs.records r ON r.id=b.record_id JOIN "
                "mofs.source_tables t ON t.id=r.table_id\n JOIN LATERAL "
                "jsonb_array_elements_text(CASE WHEN "
                "jsonb_typeof(t.headers_json::jsonb)='array' THEN "
                "t.headers_json::jsonb ELSE '[]'::jsonb END) WITH "
                "ORDINALITY h(field,pos) ON h.field='ARC-MOF'\n JOIN "
                "LATERAL jsonb_array_elements_text(CASE WHEN "
                "jsonb_typeof(t.headers_json::jsonb)='array' THEN "
                "t.headers_json::jsonb ELSE '[]'::jsonb END) WITH "
                "ORDINALITY db(field,pos) ON db.field='DB_num';"
            )
        )
        result("arc_membership", "mofs_clean.arc_membership", ["entity_id"])
    sql = (
        (CODE / "4_Database/reconstruction/repair_context.sql")
        .read_text()
        .replace("mof_id", "framework_id")
    )
    if not completed("core_observation_bindings"):
        start = sql.index("CREATE TABLE mofs_context.core_diameter_input AS")
        end = sql.index("ALTER TABLE mofs_context.core_observations", start)
        block = (
            sql[start:end]
            .replace(
                "CREATE TABLE mofs_context.core_diameter_input AS",
                "INSERT INTO mofs_context.core_diameter_input",
            )
            .replace(
                (
                    "CREATE TABLE mofs_context.core_observations (LIKE "
                    "mofs.observations);"
                ),
                "",
            )
        )
        query(block)
        result(
            "core_observation_bindings",
            "mofs_context.core_observations",
            ["observation_id"],
        )
    if not completed("arc_conditions"):
        start = sql.index("CREATE TABLE mofs_context.arc_conditions AS")
        end = sql.index("ANALYZE mofs_context.arc_conditions", start)
        block = (
            sql[start:end]
            .replace(
                "CREATE TABLE mofs_context.arc_conditions AS",
                (
                    "INSERT INTO "
                    "mofs_context.arc_conditions(source_file,temperature_k,c"
                    "omponent_pressure_bar,p0_bar,p1_bar,fugacity_bar,source"
                    "_rows)"
                ),
            )
            .replace(
                (
                    "ALTER TABLE mofs_context.arc_conditions ADD PRIMARY "
                    "KEY(source_file,temperature_k,component_pressure_bar);"
                ),
                "",
            )
            .replace(
                ("ALTER TABLE mofs_context.arc_conditions ADD COLUMN context jsonb;"),
                "",
            )
        )
        query(block)
        done("arc_conditions", compare("mofs_context.arc_conditions"))
    if not completed("area_decisions"):
        fields = [
            ("entity_id", "text"),
            ("framework_id", "bigint"),
            ("representation_id", "text"),
            ("record_id", "bigint"),
            ("kind", "text"),
            ("area_field", "text"),
            ("g_field", "text"),
            ("v_field", "text"),
            ("decision", "text"),
        ]
        load_bindings("area_decisions", "", fields)
        query(
            (
                "INSERT INTO mofs_quality.area_decisions\n SELECT "
                "b.entity_id,b.framework_id,b.representation_id,b.record"
                "_id,p.volume_a3,p.density_g_cm3,mofs_context.finite_num"
                "ber(r.payload_json::jsonb#>>'{Zeopp,density}'),b.kind,b"
                ".area_field,b.g_field,b.v_field,\n "
                "mofs_context.finite_number(r.payload_json::jsonb#>>ARRA"
                "Y['Zeopp',b.area_field]),mofs_context.finite_number(r.p"
                "ayload_json::jsonb#>>ARRAY['Zeopp',b.g_field]),mofs_con"
                "text.finite_number(r.payload_json::jsonb#>>ARRAY['Zeopp"
                "',b.v_field]),b.decision\n FROM trial.area_decisions b "
                "JOIN mofs.records r ON r.id=b.record_id JOIN "
                "mofs.representations p USING(representation_id);"
            )
        )
        result("area_decisions", "mofs_quality.area_decisions", ["entity_id", "kind"])
    quality = (
        (CODE / "4_Database/reconstruction/repair_quality.sql")
        .read_text()
        .replace("mof_id", "framework_id")
    )
    if not completed("observation_override_bindings"):
        start = quality.index("CREATE TABLE mofs_quality.observation_overrides AS")
        end = quality.index("CREATE TABLE mofs_quality.withheld_observations", start)
        block = (
            quality[start:end]
            .replace(
                "CREATE TABLE mofs_quality.observation_overrides AS",
                "INSERT INTO mofs_quality.observation_overrides",
            )
            .replace(
                (
                    "ALTER TABLE mofs_quality.observation_overrides ADD "
                    "PRIMARY KEY(observation_id);"
                ),
                "",
            )
        )
        query(block)
        result(
            "observation_override_bindings",
            "mofs_quality.observation_overrides",
            ["observation_id"],
        )
    if not completed("point_override_bindings"):
        start = quality.index("CREATE TABLE mofs_quality.point_overrides AS")
        end = quality.index("CREATE VIEW mofs_context.adsorption_points", start)
        block = (
            quality[start:end]
            .replace(
                "CREATE TABLE mofs_quality.point_overrides AS",
                "INSERT INTO mofs_quality.point_overrides",
            )
            .replace(
                (
                    "ALTER TABLE mofs_quality.point_overrides ADD PRIMARY "
                    "KEY(isotherm_id,point_index,component_index);"
                ),
                "",
            )
        )
        query(block)
        result(
            "point_override_bindings",
            "mofs_quality.point_overrides",
            ["isotherm_id", "point_index", "component_index"],
        )


if __name__ == "__main__":
    main()
