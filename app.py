
"""
Flask Application for Hardware Inventory Dashboard.
Provides web UI routes, REST API endpoints, and centralized request handling.
"""
from pathlib import Path
import time
from datetime import datetime
from flask import (    Flask,    render_template,    request,    redirect,
    url_for,    flash,    jsonify,    abort)
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import secure_filename

from config import (
    SECRET_KEY,
    MAX_CONTENT_LENGTH,
    ALLOWED_EXTENSIONS,
    UPLOADS_DIR,
    HOST,
    PORT,
    APP_PREFIX,
    app_logger,
    monitoring_logger,
    predictive_logger,
    ai_logger,
    error_logger,
    DEBUG
)
from services.inventory_service import InventoryService
from services.monitoring_service import MonitoringService
from services.predictive_service import PredictiveService
from services.ai_insight_service import AIInsightService
from services.prometheus_client import PrometheusClientError

def create_app(app_prefix: str = APP_PREFIX) -> Flask:
    """Application factory for Flask app."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = SECRET_KEY
    app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

    inventory_service = InventoryService()
    monitoring_service = MonitoringService()
    predictive_service = PredictiveService(
        inventory_service=inventory_service,
        monitoring_service=monitoring_service
    )
    ai_insight_service = AIInsightService(
        inventory_service=inventory_service,
        predictive_service=predictive_service,
        monitoring_service=monitoring_service
    )

    def allowed_file(filename: str) -> bool:
        return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

    # -------------------------------------------------------------
    # WEB UI ROUTES
    # -------------------------------------------------------------

    @app.route("/")
    @app.route("/dashboard")
    def dashboard():
        """Main organization dashboard."""
        try:
            assets = inventory_service.get_assets()
            kpis = inventory_service.get_kpis()
            recent_changes = inventory_service.get_changes()[:6]
            storage_alerts = inventory_service.get_storage_alerts()

            # Map monitoring targets for asset table badges and summarize live fleet telemetry
            monitoring_map = {}
            monitored_online_count = 0
            monitored_total_count = 0
            live_targets_sample = []
            try:
                targets = monitoring_service.get_targets()
                monitored_total_count = len(targets)
                monitored_online_count = sum(1 for t in targets if t.get("online"))
                for a in assets:
                    t = monitoring_service.link_asset_to_target(a, targets)
                    c_name = a.get("asset", {}).get("computer_name")
                    if c_name and t:
                        monitoring_map[c_name] = t
                live_targets_sample = targets[:6]
            except Exception as e:
                monitoring_logger.warning(f"Failed to load monitoring map for dashboard: {e}")

            # Health timeline trend & hardware distribution for analytics charts
            health_timeline = predictive_service.get_health_status_over_time()
            hardware_families = inventory_service.get_hardware_family_distribution()
            runway_projections = predictive_service.get_storage_runway_projections()

            return render_template(
                "dashboard.html",
                assets=assets,
                kpis=kpis,
                recent_changes=recent_changes,
                storage_alerts=storage_alerts,
                monitoring_map=monitoring_map,
                monitored_online_count=monitored_online_count,
                monitored_total_count=monitored_total_count,
                live_targets_sample=live_targets_sample,
                health_timeline=health_timeline,
                hardware_families=hardware_families,
                runway_projections=runway_projections,
                at_risk_systems=predictive_service.get_top_at_risk_systems(limit=4)
            )
        except Exception as e:
            error_logger.exception("Error rendering dashboard")
            flash(f"Error loading dashboard: {str(e)}", "error")
            return render_template(
                "dashboard.html",
                assets=[],
                kpis={},
                recent_changes=[],
                storage_alerts=[],
                monitoring_map={},
                monitored_online_count=0,
                monitored_total_count=0,
                live_targets_sample=[],
                health_timeline={"dates": [], "healthy_series": [], "warning_series": [], "critical_series": [], "unknown_series": [], "timeline": []},
                hardware_families={},
                runway_projections={"critical_count": 0, "warning_count": 0, "total_monitored_drives": 0, "projections": []},
                at_risk_systems=[]
            )

    @app.route("/inventory")
    def inventory_page():
        """Asset inventory listing."""
        assets = inventory_service.get_assets()
        monitoring_map = {}
        try:
            targets = monitoring_service.get_targets()
            for asset_item in assets:
                computer_name = asset_item.get("asset", {}).get("computer_name")
                target = monitoring_service.link_asset_to_target(asset_item, targets)
                if computer_name and target:
                    monitoring_map[computer_name] = target
        except Exception as e:
            monitoring_logger.warning(f"Failed to load monitoring map for asset inventory: {e}")

        return render_template(
            "inventory.html",
            assets=assets,
            monitoring_map=monitoring_map
        )

    @app.route("/computers", methods=["GET"])
    @app.route("/computers/mapping", methods=["GET"])
    def computers_page():
        """Dedicated Computer-to-User mapping page."""
        assets = inventory_service.get_assets()
        mappings = inventory_service.get_user_mappings()
        selected_computer = request.args.get("computer", "").strip()

        assigned_count = sum(1 for a in assets if a.get("user_mapping"))
        total_count = len(assets)
        unassigned_count = max(0, total_count - assigned_count)

        return render_template(
            "computers.html",
            assets=assets,
            mappings=mappings,
            selected_computer=selected_computer,
            total_count=total_count,
            assigned_count=assigned_count,
            unassigned_count=unassigned_count
        )

    @app.route("/computers/mapping", methods=["POST"])
    def computer_mapping_submit():
        """Handles form submission to map a computer to a user name."""
        computer_name = request.form.get("computer_name", "").strip()
        user_name = request.form.get("user_name", "").strip()
        department = request.form.get("department", "").strip()
        notes = request.form.get("notes", "").strip()

        ok, msg, _ = inventory_service.save_computer_user_mapping(
            computer_name=computer_name,
            user_name=user_name,
            department=department,
            notes=notes
        )
        flash(msg, "success" if ok else "error")
        return redirect(url_for("computers_page"))

    @app.route("/computers/unassign/<path:computer_name>", methods=["POST"])
    def computer_unassign_submit(computer_name: str):
        """Removes user assignment for a computer."""
        ok, msg = inventory_service.delete_computer_user_mapping(computer_name)
        flash(msg, "success" if ok else "warning")
        return redirect(url_for("computers_page"))

    @app.route("/pc/<computer_name>")
    def pc_details(computer_name: str):
        """Detailed specification and health page for an individual PC."""
        asset_data = inventory_service.get_asset_by_name(computer_name) if hasattr(inventory_service, "get_asset_by_name") else inventory_service.get_latest_snapshot(computer_name)
        if not asset_data:
            flash(f"Computer '{computer_name}' not found in inventory.", "warning")
            return redirect(url_for("dashboard"))

        history = inventory_service.get_snapshot_history(computer_name)
        health = asset_data.get("health", {})
        user_mapping = inventory_service.get_mapping_for_computer(computer_name)

        # Find matching monitoring target if available
        monitoring_target = None
        try:
            targets = monitoring_service.get_targets()
            monitoring_target = monitoring_service.link_asset_to_target(asset_data, targets)
        except Exception as e:
            monitoring_logger.warning(f"Failed to fetch monitoring targets for pc_details: {e}")

        return render_template(
            "pc_details.html",
            asset=asset_data.get("asset", {}),
            os=asset_data.get("os", {}),
            cpu=asset_data.get("cpu", []),
            ram=asset_data.get("ram", []),
            total_ram_gb=asset_data.get("total_ram_gb", "N/A"),
            storage=asset_data.get("storage", []),
            drives=asset_data.get("drives", []),
            gpu=asset_data.get("gpu", []),
            monitors=asset_data.get("monitors", []),
            keyboards=asset_data.get("keyboards", []),
            mice=asset_data.get("mice", []),
            usb_devices=asset_data.get("usb_devices", []),
            network_adapters=asset_data.get("network_adapters", []),
            motherboard=asset_data.get("motherboard", {}),
            bios=asset_data.get("bios", {}),
            installed_software=asset_data.get("installed_software", []),
            software_count=asset_data.get("software_count", len(asset_data.get("installed_software", []))),
            health=health,
            history=history,
            monitoring_target=monitoring_target,
            user_mapping=user_mapping
        )

    @app.route("/monitoring")
    def monitoring_dashboard():
        """Live Hardware Monitoring Dashboard (Pipeline B)."""
        selected_target = request.args.get("instance", "").strip()
        selected_pc = request.args.get("pc", "").strip()

        targets = []
        try:
            targets = monitoring_service.get_targets()
        except Exception as e:
            monitoring_logger.warning(f"Failed to fetch monitoring targets for dashboard UI: {e}")
            flash(f"Prometheus monitoring status notice: {str(e)}", "warning")

        # Resolve selected target
        active_target = None
        if selected_target:
            for t in targets:
                if t["instance"] == selected_target:
                    active_target = t
                    break
        elif selected_pc:
            for t in targets:
                if t["name"].lower() == selected_pc.lower():
                    active_target = t
                    break

        if not active_target and targets:
            # Pick first online target, or first target
            online_targets = [t for t in targets if t.get("online")]
            active_target = online_targets[0] if online_targets else targets[0]

        return render_template(
            "monitoring.html",
            targets=targets,
            active_target=active_target
        )

    @app.route("/changes")
    def changes():
        """Hardware changes audit log with filtering."""
        comp_filter = request.args.get("computer", "").strip()
        comp_type_filter = request.args.get("component", "").strip()
        change_type_filter = request.args.get("change_type", "").strip()
        date_filter = request.args.get("date", "").strip()

        filters = {
            "computer_name": comp_filter,
            "component_type": comp_type_filter,
            "change_type": change_type_filter,
            "date": date_filter
        }

        changes_list = inventory_service.get_changes(filters)
        unique_systems_count = len({c.get("computer_name") for c in changes_list if c.get("computer_name")})
        return render_template(
            "changes.html",
            changes=changes_list,
            filters=filters,
            unique_systems_count=unique_systems_count
        )

    @app.route("/alerts")
    def alerts():
        """Storage capacity alerts and upgrade recommendations."""
        storage_alerts = inventory_service.get_storage_alerts()
        recommendations = inventory_service.get_upgrade_recommendations()
        return render_template("alerts.html", storage_alerts=storage_alerts, recommendations=recommendations)

    @app.route("/upload", methods=["GET"])
    def upload_page():
        """Upload interface for health check reports."""
        return render_template("upload.html")

    @app.route("/upload", methods=["POST"])
    def upload_files():
        """Processes one or multiple uploaded TXT files."""
        if "files" not in request.files:
            flash("No file part in upload request.", "error")
            return redirect(url_for("upload_page"))

        uploaded_files = request.files.getlist("files")
        if not uploaded_files or uploaded_files[0].filename == "":
            flash("No files selected for upload.", "warning")
            return redirect(url_for("upload_page"))

        success_count = 0
        duplicate_count = 0
        error_count = 0

        for file in uploaded_files:
            if not file or not file.filename:
                continue

            filename = secure_filename(file.filename)
            if not allowed_file(filename):
                flash(f"File '{filename}' rejected: Only .txt files are allowed.", "warning")
                error_count += 1
                continue

            try:
                # Read content safely
                content = file.read().decode("utf-8", errors="replace")
                if not content.strip():
                    flash(f"File '{filename}' is empty.", "error")
                    error_count += 1
                    continue

                # Save copy to uploads/
                UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
                temp_path = UPLOADS_DIR / filename
                with open(temp_path, "w", encoding="utf-8") as f:
                    f.write(content)

                ok, msg, _ = inventory_service.process_report_file(temp_path, filename)
                if ok:
                    success_count += 1
                elif "duplicate" in msg.lower():
                    duplicate_count += 1
                    flash(msg, "warning")
                else:
                    error_count += 1
                    flash(msg, "error")

            except Exception as e:
                error_count += 1
                err = f"Failed to process '{filename}': {str(e)}"
                error_logger.exception(err)
                flash(err, "error")

        if success_count > 0:
            flash(f"Successfully processed {success_count} report(s).", "success")

        if duplicate_count > 0 and success_count == 0 and error_count == 0:
            flash(f"{duplicate_count} report(s) were recognized as existing duplicate snapshots.", "info")

        return redirect(url_for("dashboard"))

    @app.route("/import-dir", methods=["POST"])
    def import_directory():
        """Scans and imports reports from a directory on the local machine."""
        dir_path_str = request.form.get("dir_path", "C:\\healthcheck").strip()
        dir_path = Path(dir_path_str)

        if not dir_path.exists() or not dir_path.is_dir():
            flash(f"Directory '{dir_path_str}' does not exist or is not a directory.", "error")
            return redirect(url_for("upload_page"))

        txt_files = list(dir_path.glob("*.txt"))
        if not txt_files:
            flash(f"No .txt files found in directory '{dir_path_str}'.", "warning")
            return redirect(url_for("upload_page"))

        imported = 0
        duplicates = 0
        errors = 0

        for file_path in txt_files:
            try:
                ok, msg, _ = inventory_service.process_report_file(file_path, file_path.name)
                if ok:
                    imported += 1
                elif "duplicate" in msg.lower():
                    duplicates += 1
                else:
                    errors += 1
            except Exception as e:
                errors += 1
                error_logger.exception(f"Error scanning file {file_path}: {e}")

        flash(
            f"Directory scan finished: {imported} imported, {duplicates} duplicates skipped, {errors} errors.",
            "success" if imported > 0 else "info"
        )
        return redirect(url_for("dashboard"))

    @app.route("/predictive")
    def predictive_dashboard():
        """Predictive Analysis & AI Insights Dashboard."""
        try:
            at_risk_systems = predictive_service.get_top_at_risk_systems(limit=10)
            health_timeline = predictive_service.get_health_status_over_time()
            runway_projections = predictive_service.get_storage_runway_projections()
            ai_insights = ai_insight_service.generate_fleet_insights(force_refresh=False)
            assets = inventory_service.get_assets()
            systems_list = sorted(list({a.get("asset", {}).get("computer_name") for a in assets if a.get("asset", {}).get("computer_name")}))

            return render_template(
                "predictive.html",
                at_risk_systems=at_risk_systems,
                health_timeline=health_timeline,
                runway_projections=runway_projections,
                ai_insights=ai_insights,
                systems_list=systems_list
            )
        except Exception as e:
            error_logger.exception("Error rendering predictive dashboard")
            flash(f"Error loading predictive dashboard: {str(e)}", "error")
            return render_template(
                "predictive.html",
                at_risk_systems=[],
                health_timeline={"dates": [], "healthy_series": [], "warning_series": [], "critical_series": [], "unknown_series": [], "timeline": []},
                runway_projections={"critical_count": 0, "warning_count": 0, "total_monitored_drives": 0, "projections": []},
                ai_insights={"content": "AI Insights are currently compiling or temporarily unavailable.", "model": "N/A", "generated_at": "N/A"},
                systems_list=[]
            )

    @app.route("/reports")
    def reports_dashboard():
        """Infrastructure audit, snapshot inventory breakdown, and export center."""
        try:
            assets = inventory_service.get_assets()
            kpis = inventory_service.get_kpis()
            storage_alerts = inventory_service.get_storage_alerts()
            recommendations = inventory_service.get_upgrade_recommendations()
            hardware_families = inventory_service.get_hardware_family_distribution()
            changes_all = inventory_service.get_changes()
            return render_template(
                "reports.html",
                assets=assets,
                kpis=kpis,
                storage_alerts=storage_alerts,
                recommendations=recommendations,
                hardware_families=hardware_families,
                changes_count=len(changes_all)
            )
        except Exception as e:
            error_logger.exception("Error rendering reports dashboard")
            flash(f"Error loading reports: {str(e)}", "error")
            return render_template("reports.html", assets=[], kpis={}, storage_alerts=[], recommendations=[], hardware_families={}, changes_count=0)

    @app.route("/settings")
    def settings_page():
        """Control Center system configurations, monitoring health thresholds, and connection status."""
        from config import (
            PROMETHEUS_URL,
            PROMETHEUS_TIMEOUT,
            MONITORING_CACHE_TTL_SECONDS,
            LOW_STORAGE_WARNING_PERCENT,
            LOW_STORAGE_CRITICAL_PERCENT,
            RECOMMENDED_MIN_RAM_GB,
            RECOMMENDED_MIN_CPU_CORES,
            NVIDIA_BASE_URL,
            NVIDIA_MODEL,
            NVIDIA_API_KEY,
            AI_INSIGHTS_CACHE_TTL_SECONDS,
            MONITORED_SERVICES,
            MONITORED_PROCESSES
        )
        settings_info = {
            "prometheus": {
                "url": PROMETHEUS_URL,
                "timeout": PROMETHEUS_TIMEOUT,
                "cache_ttl": MONITORING_CACHE_TTL_SECONDS,
                "status": "Configured" if PROMETHEUS_URL else "Not Set"
            },
            "thresholds": {
                "storage_warning_pct": LOW_STORAGE_WARNING_PERCENT,
                "storage_critical_pct": LOW_STORAGE_CRITICAL_PERCENT,
                "min_ram_gb": RECOMMENDED_MIN_RAM_GB,
                "min_cpu_cores": RECOMMENDED_MIN_CPU_CORES
            },
            "ai": {
                "base_url": NVIDIA_BASE_URL,
                "model": NVIDIA_MODEL,
                "has_key": bool(NVIDIA_API_KEY and len(NVIDIA_API_KEY) > 5),
                "cache_ttl": AI_INSIGHTS_CACHE_TTL_SECONDS
            },
            "monitored_services": MONITORED_SERVICES,
            "monitored_processes": MONITORED_PROCESSES
        }
        return render_template("settings.html", settings=settings_info)

    @app.route("/api/reports/export", methods=["GET"])
    def api_reports_export():
        """Exports a standardized fleet inventory and health summary as JSON for audit compliance."""
        assets = inventory_service.get_assets()
        kpis = inventory_service.get_kpis()
        alerts = inventory_service.get_storage_alerts()
        recs = inventory_service.get_upgrade_recommendations()
        return jsonify({
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "kpis": kpis,
            "total_assets": len(assets),
            "storage_alerts_count": len(alerts),
            "recommendations_count": len(recs),
            "assets": [
                {
                    "computer_name": a.get("asset", {}).get("computer_name"),
                    "ip_address": a.get("asset", {}).get("ip_address"),
                    "manufacturer": a.get("asset", {}).get("manufacturer"),
                    "model": a.get("asset", {}).get("model"),
                    "os": a.get("os", {}).get("name"),
                    "total_ram_gb": a.get("total_ram_gb"),
                    "health_status": a.get("health", {}).get("overall"),
                    "report_date": a.get("asset", {}).get("report_date")
                }
                for a in assets
            ]
        })

    # -------------------------------------------------------------
    # REST API ENDPOINTS
    # -------------------------------------------------------------

    @app.route("/api/assets", methods=["GET"])
    def api_assets():
        """Returns JSON list of all assets with latest specs and health."""
        assets = inventory_service.get_assets()
        return jsonify({"count": len(assets), "assets": assets})

    @app.route("/api/assets/<computer_name>", methods=["GET"])
    def api_asset_detail(computer_name: str):
        """Returns JSON for a specific computer and its snapshot history."""
        asset = inventory_service.get_latest_snapshot(computer_name)
        if not asset:
            return jsonify({"error": f"Computer '{computer_name}' not found"}), 404
        history = inventory_service.get_snapshot_history(computer_name)
        return jsonify({"asset": asset, "history": history})

    @app.route("/api/computers/mappings", methods=["GET"])
    def api_computer_mappings_list():
        """Returns all computer-to-user mappings."""
        mappings = inventory_service.get_user_mappings()
        return jsonify({"count": len(mappings), "mappings": mappings})

    @app.route("/api/computers/mappings/<path:computer_name>", methods=["GET"])
    def api_computer_mapping_detail(computer_name: str):
        """Returns the user mapping for a specific computer."""
        mapping = inventory_service.get_mapping_for_computer(computer_name)
        if not mapping:
            return jsonify({"error": f"No user mapping found for '{computer_name}'"}), 404
        return jsonify({"mapping": mapping})

    @app.route("/api/computers/mappings", methods=["POST"])
    def api_computer_mapping_save():
        """Creates or updates a computer-to-user mapping via JSON payload."""
        payload = request.get_json(silent=True) or {}
        computer_name = str(payload.get("computer_name", "")).strip()
        user_name = str(payload.get("user_name", "")).strip()
        department = str(payload.get("department", "")).strip()
        notes = str(payload.get("notes", "")).strip()

        ok, msg, mapping = inventory_service.save_computer_user_mapping(
            computer_name=computer_name,
            user_name=user_name,
            department=department,
            notes=notes
        )
        if not ok:
            return jsonify({"success": False, "error": msg}), 400
        return jsonify({"success": True, "message": msg, "mapping": mapping}), 200

    @app.route("/api/computers/mappings/<path:computer_name>", methods=["DELETE"])
    def api_computer_mapping_delete(computer_name: str):
        """Deletes the user mapping for a specific computer."""
        ok, msg = inventory_service.delete_computer_user_mapping(computer_name)
        if not ok:
            return jsonify({"success": False, "error": msg}), 404
        return jsonify({"success": True, "message": msg}), 200

    @app.route("/api/changes", methods=["GET"])
    def api_changes():
        """Returns JSON list of hardware changes with optional query filters."""
        filters = {
            "computer_name": request.args.get("computer", "").strip(),
            "component_type": request.args.get("component", "").strip(),
            "change_type": request.args.get("change_type", "").strip(),
            "date": request.args.get("date", "").strip()
        }
        changes_list = inventory_service.get_changes(filters)
        unique_systems_count = len({c.get("computer_name") for c in changes_list if c.get("computer_name")})
        return jsonify({
            "count": len(changes_list),
            "changes": changes_list,
            "systems_count": unique_systems_count
        })

    @app.route("/api/alerts", methods=["GET"])
    def api_alerts():
        """Returns JSON list of storage alerts and upgrade recommendations."""
        storage_alerts = inventory_service.get_storage_alerts()
        recommendations = inventory_service.get_upgrade_recommendations()
        return jsonify({
            "storage_alerts": storage_alerts,
            "upgrade_recommendations": recommendations
        })

    @app.route("/api/upload", methods=["POST"])
    def api_upload():
        """API endpoint for automated report ingestion."""
        if "file" not in request.files and "files" not in request.files:
            return jsonify({"error": "No file uploaded in form-data"}), 400

        files = request.files.getlist("files") or [request.files["file"]]
        results = []

        for file in files:
            filename = secure_filename(file.filename)
            if not allowed_file(filename):
                results.append({"filename": filename, "success": False, "message": "Invalid file extension"})
                continue

            content = file.read().decode("utf-8", errors="replace")
            ok, msg, data = inventory_service.process_report_file(content, filename)
            results.append({
                "filename": filename,
                "success": ok,
                "message": msg,
                "computer_name": data.get("asset", {}).get("computer_name") if data else None
            })

        return jsonify({"processed": len(results), "results": results})

    # -------------------------------------------------------------
    # LIVE MONITORING REST API ENDPOINTS (Pipeline B)
    # -------------------------------------------------------------

    @app.route("/api/monitoring/targets", methods=["GET"])
    def api_monitoring_targets():
        """
        Discovers active and inactive Windows monitoring targets from Prometheus.
        Returns: { "data": [ { "name": ..., "instance": ..., "online": ... } ] }
        """
        try:
            bypass_cache = request.args.get("refresh", "").lower() in ("1", "true")
            targets = monitoring_service.get_targets(bypass_cache=bypass_cache)
            # Format normalized response
            data = [
                {
                    "name": t["name"],
                    "instance": t["instance"],
                    "job": t.get("job", "windows"),
                    "online": t["online"]
                }
                for t in targets
            ]
            return jsonify({"data": data, "count": len(data)})
        except PrometheusClientError as pce:
            return jsonify(pce.to_dict()), pce.status_code
        except Exception as e:
            monitoring_logger.exception("Unexpected error discovering monitoring targets")
            return jsonify({
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Failed to discover monitoring targets"
                }
            }), 500

    @app.route("/api/monitoring/<path:instance>/current", methods=["GET"])
    def api_monitoring_current(instance: str):
        """
        Returns normalized live metrics for a specific Windows machine.
        If the endpoint is offline (up=0), returns online=false without error.
        """
        instance = instance.strip()
        if not monitoring_service.validate_instance(instance):
            return jsonify({
                "error": {
                    "code": "INVALID_INSTANCE",
                    "message": f"Invalid instance format: '{instance}'. Expected host:port."
                }
            }), 400

        try:
            bypass_cache = request.args.get("refresh", "").lower() in ("1", "true")
            metrics_data = monitoring_service.get_current_metrics(instance, bypass_cache=bypass_cache)

            # Flatten network fields for backwards/convenience compatibility
            net_dict = metrics_data.get("metrics", {}).get("network") or {}
            metrics_obj = dict(metrics_data.get("metrics", {}))
            metrics_obj["network_receive_bytes_sec"] = net_dict.get("receive_bytes_sec")
            metrics_obj["network_send_bytes_sec"] = net_dict.get("send_bytes_sec")

            return jsonify({
                "name": metrics_data.get("name"),
                "instance": metrics_data.get("instance"),
                "online": metrics_data.get("online"),
                "status": metrics_data.get("status"),
                "status_detail": metrics_data.get("status_detail"),
                "metrics": metrics_obj,
                "timestamp": metrics_data.get("timestamp")
            })
        except PrometheusClientError as pce:
            return jsonify(pce.to_dict()), pce.status_code
        except ValueError as ve:
            return jsonify({"error": {"code": "INVALID_PARAMETER", "message": str(ve)}}), 400
        except Exception as e:
            monitoring_logger.exception(f"Unexpected error retrieving current metrics for {instance}")
            return jsonify({
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Failed to retrieve live monitoring metrics"
                }
            }), 500

    @app.route("/api/monitoring/<path:instance>/history", methods=["GET"])
    def api_monitoring_history(instance: str):
        """
        Returns historical time-series metric data from Prometheus /api/v1/query_range.
        Query params: metric (cpu, memory, disk_read, disk_write, network_rx, network_tx), range (1h, 6h, 24h), step.
        """
        instance = instance.strip()
        if not monitoring_service.validate_instance(instance):
            return jsonify({
                "error": {
                    "code": "INVALID_INSTANCE",
                    "message": f"Invalid instance format: '{instance}'. Expected host:port."
                }
            }), 400

        metric_name = request.args.get("metric", "cpu").strip().lower()
        time_range = request.args.get("range", "1h").strip()
        step = request.args.get("step")

        try:
            history_data = monitoring_service.get_historical_metrics(
                instance=instance,
                metric_name=metric_name,
                time_range=time_range,
                step=step
            )
            return jsonify(history_data)
        except PrometheusClientError as pce:
            return jsonify(pce.to_dict()), pce.status_code
        except ValueError as ve:
            return jsonify({"error": {"code": "INVALID_PARAMETER", "message": str(ve)}}), 400
        except Exception as e:
            monitoring_logger.exception(f"Unexpected error retrieving history for {instance}: {e}")
            return jsonify({
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Failed to retrieve historical monitoring metrics"
                }
            }), 500

    # -------------------------------------------------------------
    # PREDICTIVE ANALYSIS & AI INSIGHTS REST APIs
    # -------------------------------------------------------------

    @app.route("/api/predictive/at-risk", methods=["GET"])
    def api_predictive_at_risk():
        """Returns top at-risk systems ranked by composite failure risk score."""
        try:
            limit = int(request.args.get("limit", 10))
            systems = predictive_service.get_top_at_risk_systems(limit=limit)
            return jsonify({
                "count": len(systems),
                "systems": systems
            })
        except Exception as e:
            predictive_logger.exception("Error in /api/predictive/at-risk")
            return jsonify({"error": str(e)}), 500

    @app.route("/api/predictive/timeline", methods=["GET"])
    def api_predictive_timeline():
        """Returns fleet health history timeline and storage exhaustion runway projections."""
        try:
            timeline = predictive_service.get_health_status_over_time()
            runway = predictive_service.get_storage_runway_projections()
            return jsonify({
                "health_timeline": timeline,
                "storage_runway": runway
            })
        except Exception as e:
            predictive_logger.exception("Error in /api/predictive/timeline")
            return jsonify({"error": str(e)}), 500

    @app.route("/api/ai/insights", methods=["GET", "POST"])
    def api_ai_insights():
        """Generates or retrieves cached AI insights via NVIDIA Nemotron."""
        try:
            force_refresh = False
            if request.method == "POST":
                data = request.get_json(silent=True) or {}
                force_refresh = bool(data.get("refresh", False)) or (request.args.get("refresh", "").lower() in ("1", "true"))
            else:
                force_refresh = request.args.get("refresh", "").lower() in ("1", "true")

            insights = ai_insight_service.generate_fleet_insights(force_refresh=force_refresh)
            return jsonify(insights)
        except Exception as e:
            ai_logger.exception("Error in /api/ai/insights")
            return jsonify({"error": str(e)}), 500

    @app.route("/api/ai/ask", methods=["POST"])
    def api_ai_ask():
        """Answers ad-hoc administrator inquiries regarding fleet health via NVIDIA Nemotron."""
        try:
            payload = request.get_json(silent=True) or {}
            question = payload.get("question", "").strip()
            system_value = payload.get("system")
            if system_value is not None and not isinstance(system_value, str):
                return jsonify({"error": "'system' must be a string or null"}), 400
            system_filter = (system_value or "").strip() or None

            if not question:
                return jsonify({"error": "Question parameter is required"}), 400

            result = ai_insight_service.ask_ai_question(question, system_context_filter=system_filter)
            return jsonify(result)
        except Exception as e:
            ai_logger.exception("Error in /api/ai/ask")
            return jsonify({"error": str(e)}), 500

    @app.route("/api/ai/chat", methods=["POST"])
    def api_ai_chat():
        """
        Multi-turn conversational hardware diagnostics and IT engineering chat
        powered by NVIDIA NIM Mistral-Nemotron with local heuristic fallbacks.
        """
        try:
            payload = request.get_json(silent=True) or {}
            messages = payload.get("messages", [])
            system_value = payload.get("system")
            if system_value is not None and not isinstance(system_value, str):
                return jsonify({"error": "'system' must be a string or null"}), 400
            system_filter = (system_value or "").strip() or None

            if not messages or not isinstance(messages, list):
                return jsonify({"error": "A valid non-empty 'messages' list is required.", "code": "INVALID_MESSAGES"}), 400

            result = ai_insight_service.chat_hardware_assistant(
                messages=messages,
                system_context_filter=system_filter
            )
            if not result.get("success", False) and "error" in result:
                return jsonify(result), 400

            return jsonify(result)
        except Exception as e:
            ai_logger.exception("Error in /api/ai/chat")
            return jsonify({"error": str(e), "success": False}), 500

    # -------------------------------------------------------------
    # ERROR HANDLERS
    # -------------------------------------------------------------

    @app.errorhandler(404)
    def handle_404(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found", "status_code": 404}), 404
        return render_template("base.html"), 404

    @app.errorhandler(500)
    def handle_500(e):
        error_logger.exception("Internal Server Error")
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error", "status_code": 500}), 500
        return "Internal Server Error", 500

    proxied_wsgi = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
    normalized_prefix = (app_prefix or "").strip()
    if normalized_prefix and not normalized_prefix.startswith("/"):
        normalized_prefix = f"/{normalized_prefix}"
    normalized_prefix = normalized_prefix.rstrip("/")

    if normalized_prefix:
        # Serve at both root (/) and the configured subpath (e.g. /aiinv/)
        app.wsgi_app = DispatcherMiddleware(proxied_wsgi, {normalized_prefix: proxied_wsgi})
    else:
        app.wsgi_app = proxied_wsgi

    return app

if __name__ == "__main__":
    application = create_app()
    app_logger.info(f"Starting Hardware Inventory web server on http://{HOST}:{PORT} (prefix: {APP_PREFIX or '/'})")
    application.run(host=HOST, port=PORT, debug=DEBUG)
