import unittest

from backend.visualization import Visualization, collect_visualization


NETWORK = {
    "query": {"heft": "4", "date_from": None, "date_to": None, "entity_uuid": None,
              "include_subentries": True, "roles": None, "min_weight": 1, "limit": 30},
    "nodes": [
        {"uuid": "person-1", "label": "Person A", "pagerank": 1.5, "degree": 3, "community": 7},
        {"uuid": "person-2", "label": "Person B", "pagerank": 0.5, "degree": 1, "community": 7},
    ],
    "edges": [{"source": "person-1", "target": "person-2", "weight": 2,
               "regesta": [{"identifier": "[RI XIII] H. 4 n. 41", "exchangeIdentifier": None,
                            "urn": None, "url": None}], "roles": []}],
    "communities": [{"id": 7, "size": 2, "top_members": ["Person A", "Person B"]}],
    "stats": {"persons": 2, "pairs": 1, "communities": 1},
}


class NetworkVisualizationTests(unittest.TestCase):
    def test_preserves_network_nodes_edges_and_evidence(self):
        visualization = Visualization()
        collect_visualization(visualization, "person_network", NETWORK)
        self.assertEqual(visualization.network[0].model_dump(), NETWORK)

    def test_ignores_empty_and_malformed_networks(self):
        visualization = Visualization()
        empty = {**NETWORK, "nodes": [], "edges": []}
        malformed = {**NETWORK, "nodes": [{"uuid": "person-1"}]}
        with self.assertLogs("backend.visualization", level="WARNING"):
            collect_visualization(visualization, "person_network", [empty, malformed])
        self.assertEqual(visualization.network, [])
