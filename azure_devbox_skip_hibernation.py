# Requirements: pip install
# azure-identity
# azure-identity-broker
# azure-developer-devcenter
# azure-mgmt-resourcegraph
# pytz

import argparse
import datetime
import logging
import sys
import time

import pytz
import win32gui
from azure.developer.devcenter import DevCenterClient
from azure.developer.devcenter.models import DevBoxActionType
from azure.identity import AzureCliCredential, ChainedTokenCredential, InteractiveBrowserCredential
from azure.identity.broker import InteractiveBrowserBrokerCredential
from azure.mgmt.resourcegraph import ResourceGraphClient
from azure.mgmt.resourcegraph.models import QueryRequest, QueryRequestOptions

LOG_FORMAT = '%(asctime)s.%(msecs)03d %(levelname)s %(module)s: %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'


class MaxLevelFilter(logging.Filter):
    def __init__(self, max_level):
        super().__init__()
        self.max_level = max_level

    def filter(self, record):
        return record.levelno <= self.max_level


def configure_logging():
    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(logging.INFO)
    stdout_handler.addFilter(MaxLevelFilter(logging.WARNING))
    stdout_handler.setFormatter(formatter)

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(logging.ERROR)
    stderr_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(logging.WARNING)
    root_logger.addHandler(stdout_handler)
    root_logger.addHandler(stderr_handler)


configure_logging()
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

MSFT_TENANT_ID = "72f988bf-86f1-41af-91ab-2d7cd011db47"
DEFAULT_INTERVAL_HOURS = 1.0
DEFAULT_LOOKAHEAD_HOURS = 24.0
DEFAULT_DISPLAY_TIMEZONE = "Asia/Shanghai"

resource_graph_query_request = QueryRequest(
    query='''
        Resources
        | where type in~ ('microsoft.devcenter/projects')
        | where properties['provisioningState'] =~ 'Succeeded'
        | project id, location, tenantId, name, properties, type
    ''',
    options=QueryRequestOptions(
        allow_partial_scopes=True,
    ),
)

# DevCenter clients
dev_center_clients = {}  # {endpoint: DevCenterClient}


def build_credential():
    parent_window_handle = 0
    try:
        parent_window_handle = win32gui.GetForegroundWindow()
    except Exception:
        logger.debug("Unable to read foreground window handle", exc_info=True)

    credential_chain = [
        AzureCliCredential(tenant_id=MSFT_TENANT_ID),
    ]
    broker_kwargs = {
        "tenant_id": MSFT_TENANT_ID,
        "use_default_broker_account": True,
    }
    if parent_window_handle:
        broker_kwargs["parent_window_handle"] = parent_window_handle

    credential_chain.append(InteractiveBrowserBrokerCredential(**broker_kwargs))
    credential_chain.append(InteractiveBrowserCredential(tenant_id=MSFT_TENANT_ID))
    return ChainedTokenCredential(*credential_chain)


def get_dev_center_client(dev_center_uri, credential):
    if dev_center_uri not in dev_center_clients:
        dev_center_clients[dev_center_uri] = DevCenterClient(endpoint=dev_center_uri, credential=credential)
    return dev_center_clients[dev_center_uri]


def skip_hibernation_for_all_dev_boxes(resource_graph_client, credential, lookahead_hours, display_timezone):
    logger.info("=====================================")

    logger.info("Querying DevBox projects from Azure Resource Graph")
    resource_graph_query_response = resource_graph_client.resources(
        query=resource_graph_query_request,
    )
    logger.info(f"Found {resource_graph_query_response.count} DevBox projects")
    if resource_graph_query_response.count != resource_graph_query_response.total_records:
        logger.warning("Partial results returned. Please increase the query limit if needed.")

    timezone = pytz.timezone(display_timezone)
    lookahead = datetime.timedelta(hours=lookahead_hours)

    for resource in resource_graph_query_response.data:
        project_name = resource['name']
        logger.info(f"Checking project {project_name}")
        # get or create DevCenter client
        dev_center_uri = resource['properties']["devCenterUri"]
        dev_center_client = get_dev_center_client(dev_center_uri=dev_center_uri, credential=credential)
        # get all dev boxes in the project
        dev_boxes = list(dev_center_client.list_dev_boxes(project_name=project_name, user_id="me"))
        logger.info(f"Found {len(dev_boxes)} dev boxes in project {project_name}")
        for dev_box in dev_boxes:
            logger.info(f"Checking dev box {dev_box.name}")
            dev_box_actions = list(dev_center_client.list_dev_box_actions(
                project_name=dev_box.project_name,
                user_id="me",
                dev_box_name=dev_box.name
            ))
            logger.info(f"Found {len(dev_box_actions)} actions in dev box {dev_box.name}")
            for action in dev_box_actions:
                logger.info(f"Checking action {action.name}")
                if action.action_type == DevBoxActionType.STOP:
                    logger.info(f"Found hibernation action in dev box {dev_box.name}")
                    if not action.next or not action.next.scheduled_time:
                        logger.info(f"Skipping action {action.name} because it has no scheduled time")
                        continue

                    scheduled_time = action.next.scheduled_time
                    if scheduled_time.tzinfo is None:
                        scheduled_time = scheduled_time.replace(tzinfo=datetime.UTC)

                    # skip hibernation if the next scheduled time is within 24 hours
                    if scheduled_time - datetime.datetime.now(datetime.UTC) < lookahead:
                        logger.info(f"Skipping hibernation for dev box {dev_box.name}")
                        dev_center_client.skip_dev_box_action(
                            project_name=dev_box.project_name,
                            user_id="me",
                            dev_box_name=dev_box.name,
                            action_name=action.name
                        )
                        logger.info(f"Skipped hibernation for dev box {dev_box.name}")
                    else:
                        logger.info(
                            f"Next hibernation for dev box {dev_box.name} is scheduled in more than 24 hours: "
                            f"{scheduled_time.astimezone(timezone)}"
                        )


def parse_args():
    parser = argparse.ArgumentParser(
        description="Skip upcoming Azure Dev Box hibernation actions.",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Keep running and repeat at the configured interval.",
    )
    parser.add_argument(
        "--interval-hours",
        type=float,
        default=DEFAULT_INTERVAL_HOURS,
        help=f"Loop interval in hours when --loop is enabled (default: {DEFAULT_INTERVAL_HOURS}).",
    )
    parser.add_argument(
        "--lookahead-hours",
        type=float,
        default=DEFAULT_LOOKAHEAD_HOURS,
        help=(
            f"Skip hibernation when the scheduled time is within this many hours "
            f"(default: {DEFAULT_LOOKAHEAD_HOURS})."
        ),
    )
    parser.add_argument(
        "--display-timezone",
        default=DEFAULT_DISPLAY_TIMEZONE,
        help=f"Timezone used for log display (default: {DEFAULT_DISPLAY_TIMEZONE}).",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    credential = build_credential()
    resource_graph_client = ResourceGraphClient(credential)

    while True:
        try:
            skip_hibernation_for_all_dev_boxes(
                resource_graph_client=resource_graph_client,
                credential=credential,
                lookahead_hours=args.lookahead_hours,
                display_timezone=args.display_timezone,
            )
        except KeyboardInterrupt:
            logger.info("Interrupted by user, exiting.")
            return 130
        except Exception:
            logger.exception("Failed while processing Dev Boxes")
            if not args.loop:
                return 1

        if not args.loop:
            return 0

        logger.info(f"Sleeping for {args.interval_hours} hour(s)")
        time.sleep(max(args.interval_hours, 0) * 60 * 60)


if __name__ == "__main__":
    raise SystemExit(main())