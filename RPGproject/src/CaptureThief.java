//Minigame#3, Back-end class by Kai C.

import java.util.ArrayList;
import java.util.List;

public class CaptureThief {
    private int[][] grid;
    private final static int player = 0;
    private final static int computer = 1;
    private final static int empty = 2;
    private final static int possible = 3;
    private final static int playerSelect = 4;
    private final static int tree = 5;
    private final static int maxMove = 30;
    private static int move;

    CaptureThief() {
        grid = new int[5][8];
        move = 0;

        for(int row=0;row<grid.length;row++)
            for(int col=0;col<grid[0].length;col++)
                grid[row][col] = empty;
        grid[1][0] = player;
        grid[3][0] = player;

        int count=0;
        int randRow;
        int randCol;
        while(count<4) {
            randRow = (int)(Math.random()*5);
            randCol = (int)(Math.random()*8);
            if(grid[randRow][randCol]==empty) {
                grid[randRow][randCol]=tree;
            }
            count++;
        }
        List<int[]> candidates = new ArrayList<>();
        List<int[]> fallback = new ArrayList<>();
        for(int r = 0; r < grid.length; r++) {
            for(int c = 2; c < grid[0].length; c++) {
                if(grid[r][c] == empty) {
                    fallback.add(new int[]{r, c});
                    if(hasEmptyNeighbor(r, c)) {
                        candidates.add(new int[]{r, c});
                    }
                }
            }
        }
        List<int[]> pool = !candidates.isEmpty() ? candidates : fallback;
        int[] chosen = pool.get((int)(Math.random() * pool.size()));
        grid[chosen[0]][chosen[1]] = computer;
    }

    private boolean hasEmptyNeighbor(int row, int col) {
        int[][] dirs = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
        for(int[] d : dirs) {
            int nr = row + d[0];
            int nc = col + d[1];
            if(nr >= 0 && nr < grid.length && nc >= 0 && nc < grid[0].length && grid[nr][nc] == empty) {
                return true;
            }
        }
        return false;
    }
    public void playerMove(int row, int col) {
        grid[row][col]=player;
        for(int tempRow=0; tempRow<grid.length; tempRow++)
            for(int tempCol=0; tempCol<grid[0].length; tempCol++)
                if(grid[tempRow][tempCol]==possible)
                    grid[tempRow][tempCol]=empty;
                else if(grid[tempRow][tempCol]==playerSelect)
                    grid[tempRow][tempCol]=empty;
        move++;
    }
    public void playerChoose(int row, int col) {
        if(grid[row][col]==player)
            grid[row][col]=playerSelect;
        try {
            if(grid[row+1][col]==empty)
                grid[row+1][col] = possible;
        } catch(ArrayIndexOutOfBoundsException ignored) {}
        try {
            if(grid[row-1][col]==empty)
                grid[row-1][col] = possible;
        } catch(ArrayIndexOutOfBoundsException ignored) {}
        try {
            if(grid[row][col+1]==empty)
                grid[row][col+1] = possible;
        } catch(ArrayIndexOutOfBoundsException ignored) {}
        try {
            if(grid[row][col-1]==empty)
                grid[row][col-1] = possible;
        } catch(ArrayIndexOutOfBoundsException ignored) {}
    }
    public void playerCancel() {
        for(int row=0; row<grid.length; row++)
            for(int col=0; col<grid[0].length; col++)
                if(grid[row][col]==possible)
                    grid[row][col]=empty;
                else if(grid[row][col]==playerSelect)
                    grid[row][col]=player;
    }
    public void computerMove() {
        int row = -1;
        int col = -1;
        for(int tRow=0; tRow<grid.length; tRow++)
            for(int tCol=0; tCol<grid[0].length; tCol++)
                if(grid[tRow][tCol]==computer) {
                    row = tRow;
                    col = tCol;
                }
        if(row == -1) return;

        int[][] dirs = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
        List<int[]> validMoves = new ArrayList<>();
        for(int[] d : dirs) {
            int nr = row + d[0];
            int nc = col + d[1];
            if(nr >= 0 && nr < grid.length && nc >= 0 && nc < grid[0].length && grid[nr][nc] == empty) {
                validMoves.add(new int[]{nr, nc});
            }
        }
        if(!validMoves.isEmpty()) {
            int[] next = validMoves.get((int)(Math.random() * validMoves.size()));
            grid[next[0]][next[1]] = computer;
            grid[row][col] = empty;
        }
    }
    public boolean playerWin() {
        int row = -1;
        int col = -1;
        for(int tRow=0; tRow<grid.length; tRow++)
            for(int tCol=0; tCol<grid[0].length; tCol++)
                if(grid[tRow][tCol]==computer) {
                    row = tRow;
                    col = tCol;
                }
        if(row == -1) return false;
        return !hasEmptyNeighbor(row, col);
    }
    public boolean playerLost() {
        if(!playerWin() && move>=maxMove)
            return true;
        else
            return false;
    }
    public int[][] getGrid() {
        return grid;
    }
    public int[] getMoves() {
        return new int[]{maxMove, move};
    }
}
