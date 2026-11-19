# Writes the maximum of the data file received as ARG1 to ARG1.txt
stats ARG1 using 2 nooutput
set print ARG1 . ".txt"
print STATS_max
