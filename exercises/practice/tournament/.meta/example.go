package tournament

import (
	"encoding/csv"
	"fmt"
	"io"
	"sort"
)

const (
	pointsForWin  = 3
	pointsForDraw = 1
)

type outcome int

const (
	loss outcome = iota
	draw
	win
)

type inputEntry struct {
	teams    [2]string
	outcomes [2]outcome
}

type teamResult struct {
	team   string
	wins   int
	draws  int
	losses int
}

func (r teamResult) played() int {
	return r.wins + r.draws + r.losses
}

func (r teamResult) points() int {
	return r.wins*pointsForWin + r.draws*pointsForDraw
}

func readInput(reader io.Reader) ([]inputEntry, error) {
	var entries []inputEntry
	csvReader := csv.NewReader(reader)
	csvReader.Comma = ';'
	csvReader.Comment = '#'
	csvReader.FieldsPerRecord = -1 // Allow variable number of fields
	for {
		record, err := csvReader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, err
		}
		if len(record) == 3 {
			t1, t2 := record[0], record[1]
			teams := [2]string{t1, t2}
			var outcomes [2]outcome
			switch record[2] {
			case "win":
				outcomes = [2]outcome{win, loss}
			case "loss":
				outcomes = [2]outcome{loss, win}
			case "draw":
				outcomes = [2]outcome{draw, draw}
			default:
				return nil, fmt.Errorf("Invalid outcome %q", record[2])
			}
			entries = append(entries, inputEntry{teams: teams, outcomes: outcomes})
		} else {
			return nil, fmt.Errorf("Invalid record: %v", record)
		}
	}
	return entries, nil
}

func tallyEntries(entries []inputEntry) map[string]teamResult {
	standingsByTeam := make(map[string]teamResult)
	for _, entry := range entries {
		for i := range 2 {
			team := entry.teams[i]
			teamOutcome := entry.outcomes[i]
			result := standingsByTeam[team]
			result.team = team
			switch teamOutcome {
			case win:
				result.wins++
			case draw:
				result.draws++
			case loss:
				result.losses++
			}
			standingsByTeam[team] = result
		}
	}
	return standingsByTeam
}

func report(writer io.Writer, standingsByTeam map[string]teamResult) {
	standings := make([]teamResult, 0, len(standingsByTeam))
	for _, teamStats := range standingsByTeam {
		standings = append(standings, teamStats)
	}

	sort.Slice(standings, func(i, j int) bool {
		a, b := standings[i], standings[j]
		switch {
		case a.points() != b.points():
			return a.points() > b.points()
		case a.wins != b.wins:
			return a.wins > b.wins
		default:
			return a.team < b.team
		}
	})

	fmt.Fprintf(writer, "Team                           | MP |  W |  D |  L |  P\n")
	for _, teamStats := range standings {
		fmt.Fprintf(writer, "%-30s | %2d | %2d | %2d | %2d | %2d\n",
			teamStats.team, teamStats.played(), teamStats.wins, teamStats.draws, teamStats.losses, teamStats.points())
	}
}

func Tally(r io.Reader, w io.Writer) error {
	entries, err := readInput(r)
	if err != nil {
		return err
	}
	report(w, tallyEntries(entries))
	return nil
}
