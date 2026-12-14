"""Overlay measured branch pairs on a Graphviz control-flow diagram."""

from graphviz import Digraph, escape

from contractlab.analysis.flow import control_flow
from contractlab.models import Arc, Coverage, FunctionInfo


def dot_source(info: FunctionInfo, coverage: Coverage | None = None) -> tuple[str, list[Arc]]:
    flow = control_flow(info)
    executed = {tuple(arc) for arc in coverage.executed_branches} if coverage else set()
    missing = {tuple(arc) for arc in coverage.missing_branches} if coverage else set()
    unmatched = executed | missing
    graph = Digraph(
        "ContractLab",
        graph_attr={"bgcolor": "transparent", "pad": "0.12", "nodesep": "0.45", "ranksep": "0.38"},
        node_attr={"fontname": "Arial", "fontsize": "13", "shape": "box", "margin": "0.16,0.10",
                   "style": "filled,rounded", "fillcolor": "#F1F5F9", "color": "#CBD5E1", "fontcolor": "#203656"},
        edge_attr={"fontname": "Arial", "fontsize": "12", "color": "#8295AD", "fontcolor": "#475569",
                   "arrowsize": "0.65", "penwidth": "1.25"},
    )
    graph.node(str(info.start_line), f"L{info.start_line}  {info.name}()", fillcolor="#234B85",
               fontcolor="white", color="#234B85")
    graph.node(str(-info.start_line), "退出", shape="oval", style="filled")
    lines = info.source.splitlines()
    first = info.end_line - len(lines) + 1
    for line, target in flow.links.items():
        if line != info.start_line:
            graph.node(str(line), escape(f"L{line}  {lines[line - first].strip()}"))
        graph.edge(str(line), str(target))
    for branch in flow.branches:
        graph.node(str(branch.line), escape(f"L{branch.line}  {branch.condition}"), shape="diamond",
                   style="filled", fillcolor="#E9F1FF", color="#799BE0", margin="0.10,0.05")
        for label, target in (("真", branch.true_line), ("假", branch.false_line)):
            arc = branch.line, target
            style = {}
            # Ambiguous destinations and contradictory measurements stay neutral.
            if branch.true_line != branch.false_line and arc in executed ^ missing:
                unmatched.discard(arc)
                if arc in executed:
                    style = {"color": "#07825F", "fontcolor": "#066B53", "penwidth": "2.5"}
                else:
                    style = {"color": "#BD5B20", "fontcolor": "#98471D", "style": "dashed"}
            graph.edge(str(branch.line), str(target), label=label, **style)
    return graph.source, sorted(unmatched)
