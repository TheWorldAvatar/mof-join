# Persistent topology worker: one JSON request and response per explicit-cell CIF.
using CrystalNets, JSON3
CrystalNets.toggle_export(false)
const CLUSTERS = [Clustering.SingleNodes, Clustering.AllNodes,
                  Clustering.Standard, Clustering.PE]

function analyze(path)
    mktemp() do _, log
        try
            options = CrystalNets.Options(
                structure=StructureType.MOF, clusterings=CLUSTERS,
                export_input=false, export_trimmed=false, export_clusters=false,
                export_attributions=false, export_net=false, export_subnets=false)
            top = redirect_stdout(log) do
                redirect_stderr(log) do
                    determine_topology(path, options)
                end
            end
            rows = Any[]
            for (i, component) in enumerate(top), clustering in CLUSTERS
                genome = get(component, clustering, nothing)
                genome === nothing && continue
                push!(rows, Dict(
                    "component" => i, "clustering" => string(clustering),
                    "name" => genome.name, "dimension" => ndims(genome.genome),
                    "genome" => string(genome.genome), "error" => genome.error))
            end
            flush(log); seekstart(log)
            Dict("status" => "completed", "components" => length(top),
                 "results" => rows, "diagnostics" => String(read(log, 8000)))
        catch e
            Dict("status" => "error", "error" => sprint(showerror, e),
                 "results" => [])
        end
    end
end

println("@READY\t", JSON3.write(Dict(
    "julia_version" => string(VERSION),
    "crystalnets_version" => string(pkgversion(CrystalNets)))))
flush(stdout)
for line in eachline(stdin)
    request = JSON3.read(line)
    result = analyze(String(request.path))
    result["id"] = String(request.id)
    println("@RESULT\t", JSON3.write(result))
    flush(stdout)
end
