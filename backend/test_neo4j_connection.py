
import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

# Load environment variables from project root
load_dotenv()

URI = os.getenv("NEO4J_URI")
USERNAME = os.getenv("NEO4J_USERNAME")
PASSWORD = os.getenv("NEO4J_PASSWORD")
DATABASE = os.getenv("NEO4J_DATABASE")

if not all([URI, USERNAME, PASSWORD, DATABASE]):
    raise ValueError("One or more Neo4j settings are missing in .env")

driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD)
)

try:
    driver.verify_connectivity()

    with driver.session(database=DATABASE) as session:
        result = session.run("""
            RETURN
                1 AS connection_test,
                datetime() AS server_time,
                'Connected Successfully' AS status
        """)

        record = result.single()

        print("\n========== NEO4J CONNECTION ==========")
        print("Status:", record["status"])
        print("Database:", DATABASE)
        print("Test:", record["connection_test"])
        print("Server time:", record["server_time"])
        print("======================================")

finally:
    driver.close()
