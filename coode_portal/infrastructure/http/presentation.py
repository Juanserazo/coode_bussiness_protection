"""Stable public response shapes and paths for reports."""


def certificate_response(result):
    if result is None:
        return None
    response = result.copy()
    selection_id = response.pop("selection_id")
    response["report_url"] = f"/api/web-reports/{selection_id}"
    return response


def domain_response(asset):
    response = {**asset, "certificate_history": [certificate_response(item) for item in asset["certificate_history"]]}
    selection = asset["selection"]
    if selection:
        response["selection"] = {**selection, "certificate_result": certificate_response(selection["certificate_result"])}
    return response


def diagnostic_response(diagnostic):
    return {**diagnostic, "report_url": f"/api/public-diagnostics/{diagnostic['id']}/pdf"}


def observation_response(observation):
    if observation is None:
        return None
    return {**observation, "report_url": f"/api/reports/{observation['id']}"}


def store_response(asset):
    response = {**asset, "latest": observation_response(asset["latest"])}
    if "history" in asset:
        response["history"] = [observation_response(observation) for observation in asset["history"]]
    inventory = asset.get("woocommerce_inventory")
    if inventory and inventory["evaluation"]:
        response["woocommerce_inventory"] = {
            **inventory, "report_url": f"/api/woocommerce-reports/{inventory['id']}",
        }
    return response
