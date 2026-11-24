# CrystalNets on a large manifest, resumable. Writes work/crystalnets_v2.tsv: entry, clustering, result, seconds, error, warning.
# Usage (from the top folder; run_exp.sh calls it):
#   julia -t auto crystalnets_pilot/run_crystalnets_resume.jl crystalnets_pilot/work_exp [AllNodes|SingleNodes|AllNodes,SingleNodes]
# Each result is appended as soon as it is done, so the run can be stopped (Ctrl-C) and started again: finished
# structures are skipped. Structures run smallest file first, and a free thread always takes the next one, so a slow
# structure holds up only its own thread. A structure started twice without finishing (a crash or a hang) is recorded
# as an error and not tried a third time. CrystalNets' own complaints about a structure (disordered input, suspicious
# connectivity) are kept in the warning column instead of printed; fig4.py leaves those structures out.
using CrystalNets, Logging
try CrystalNets.toggle_warning(false) catch end
try CrystalNets.toggle_export(false) catch end

struct Collect <: AbstractLogger  # keeps a structure's log messages instead of printing them
    msgs::Vector{String}
end
Logging.min_enabled_level(::Collect) = Logging.Warn
Logging.shouldlog(::Collect, args...) = true
Logging.catch_exceptions(::Collect) = true
Logging.handle_message(l::Collect, level, message, args...; kwargs...) = (push!(l.msgs, string(message)); nothing)
short(m) = occursin("disordered", m) ? "disordered input" : occursin("suspicious connectivity", m) ? "suspicious connectivity" :
           replace(first(m, 80), r"\s+" => " ")

work = ARGS[1]
known = Dict("SingleNodes" => Clustering.SingleNodes, "AllNodes" => Clustering.AllNodes)
clusterings = [(String(n), known[n]) for n in split(length(ARGS) > 1 ? ARGS[2] : "AllNodes", ",")]
entries = [split(l, ",") for l in readlines(joinpath(work, "manifest.csv"))[2:end]]
jobs = [(String(e[2]), String(e[end]), c) for e in entries for c in clusterings]

tsv, started = joinpath(work, "crystalnets_v2.tsv"), joinpath(work, "started_v2.log")
done = Set{Tuple{String,String}}()
if isfile(tsv)
    for l in readlines(tsv)[2:end]
        f = split(l, '\t')
        length(f) >= 2 && push!(done, (String(f[1]), String(f[2])))
    end
else
    open(io -> println(io, "entry\tclustering\tresult\tseconds\terror\twarning"), tsv, "w")
end
out = open(tsv, "a")
starts = Dict{Tuple{String,String},Int}()
if isfile(started)
    for l in readlines(started)
        f = split(l, '\t')
        length(f) == 2 && (starts[(String(f[1]), String(f[2]))] = get(starts, (String(f[1]), String(f[2])), 0) + 1)
    end
end
for (k, n) in starts  # started twice, never finished: give up on it
    if n >= 2 && !(k in done)
        println(out, join([k[1], k[2], "", "", "started $n times without finishing (crash or hang); skipped", ""], '\t'))
        push!(done, k)
    end
end
flush(out)

slog = open(started, "a")
lk = ReentrantLock()
todo = [j for j in jobs if !((j[1], j[3][1]) in done)]
sort!(todo, by = j -> filesize(j[2]))  # smallest first: the few very large cells come last
println(length(jobs) - length(todo), " already done, ", length(todo), " to run on ", Threads.nthreads(), " threads")
ndone = Threads.Atomic{Int}(0)
t0 = time()
queue = Channel{eltype(todo)}(length(todo))
foreach(j -> put!(queue, j), todo)
close(queue)
@sync for _ in 1:Threads.nthreads()
    Threads.@spawn for (entry, cif, (cname, c)) in queue
        lock(lk) do
            println(slog, entry, '\t', cname); flush(slog)
        end
        t = time(); res = ""; err = ""; lg = Collect(String[])
        try
            r = with_logger(lg) do
                determine_topology(cif; structure=StructureType.MOF, clusterings=[c])
            end
            res = replace(string(r), r"\s+" => " ")
        catch ex
            err = replace(first(sprint(showerror, ex), 200), r"\s+" => " ")
        end
        warn = join(unique(short.(lg.msgs)), "; ")
        line = join([entry, cname, res, string(round(time() - t; digits=2)), err, warn], '\t')
        lock(lk) do
            println(out, line); flush(out)
        end
        k = Threads.atomic_add!(ndone, 1) + 1
        k % 1000 == 0 && println(k, " / ", length(todo), " done after ", round((time() - t0) / 60; digits=1), " min")
    end
end
close(out); close(slog)
println("done -> ", tsv)
