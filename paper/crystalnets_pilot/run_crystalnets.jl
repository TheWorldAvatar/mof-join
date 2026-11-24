# Run CrystalNets.jl on every CIF in the pilot manifest, once per clustering.
# Usage (from the top folder):  julia -t auto crystalnets_pilot/run_crystalnets.jl crystalnets_pilot/work
# Writes work/crystalnets.tsv: entry, clustering, result, seconds, error
using CrystalNets
try CrystalNets.toggle_warning(false) catch end
try CrystalNets.toggle_export(false) catch end

work = ARGS[1]
lines = readlines(joinpath(work, "manifest.csv"))[2:end]
entries = [split(l, ",") for l in lines]
clusterings = [("SingleNodes", Clustering.SingleNodes), ("AllNodes", Clustering.AllNodes)]
jobs = [(e[2], e[end], c) for e in entries for c in clusterings]
out = Vector{String}(undef, length(jobs))

Threads.@threads for i in eachindex(jobs)
    entry, cif, (cname, c) = jobs[i]
    t = time(); res = ""; err = ""
    try
        r = determine_topology(cif; structure=StructureType.MOF, clusterings=[c])
        res = replace(string(r), r"\s+" => " ")
    catch ex
        err = replace(first(sprint(showerror, ex), 200), r"\s+" => " ")
    end
    out[i] = join([entry, cname, res, string(round(time() - t; digits=2)), err], '\t')
end

open(joinpath(work, "crystalnets.tsv"), "w") do f
    println(f, "entry\tclustering\tresult\tseconds\terror")
    foreach(l -> println(f, l), out)
end
println("done: ", length(out), " runs -> ", joinpath(work, "crystalnets.tsv"))
