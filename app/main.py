from datetime import datetime
import logging
import sys

from core import constants
from core.paths import project_path
from frontend.app import app as web_app, database
from core.setup import run_initial_admin_setup
from vision.camera import camera
from core.metadata import APP_NAME, APP_VERSION

logger = logging.getLogger(__name__)


def configure_logging() -> None:
    log_dir = project_path("resources", "logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"app_{stamp}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
        force=True,
    )


def main() -> int:
    configure_logging()
    logger.info(f"WELCOME to {APP_NAME} v{APP_VERSION} - AI powered Smart Attendance System")

    try:
        if not run_initial_admin_setup(database):
            logger.error("Administrator setup did not complete; web app startup cancelled")
            return constants.ExitStatus.FAILURE

        if not camera.open():
            return constants.ExitStatus.FAILURE

        logger.info("Attendance web app available at http://127.0.0.1:8000")
        web_app.run(
            host="127.0.0.1",
            port=8000,
            debug=False,
            threaded=True,
            use_reloader=False,
        )
    except KeyboardInterrupt:
        logger.info("Attendance web app stopped")
    except Exception as error:
        logger.error(f"Unexpected error occurred: {error}")
        return constants.ExitStatus.FAILURE
    finally:
        camera.close()
        logging.shutdown()

    return constants.ExitStatus.SUCCESS


if __name__ == "__main__":
    sys.exit(main())
