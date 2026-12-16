{# Hand-written doc blocks for columns every bronze model shares. #}

{% docs fetched_at %}When this copy was saved, in UTC, from the fetched_at= folder. Rows repeat once per saved copy, so filter to the latest fetched_at for "now".{% enddocs %}

{% docs source_file %}The raw file this row was read from, for tracing a value back to bronze.{% enddocs %}

{% docs league_folder %}Sleeper league ID, from the league= folder. A league gets a new ID each season.{% enddocs %}

{% docs season_folder %}Season (year), from the season= folder.{% enddocs %}

{% docs week_folder %}Week number, from the week= folder.{% enddocs %}
