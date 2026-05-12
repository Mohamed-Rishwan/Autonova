import java.io.*;
import java.net.*;

public class Server {
    public static void main(String[] args) throws Exception {
        try (ServerSocket server = new ServerSocket(0)) {
            System.out.println("Server started on port: " + server.getLocalPort());
            Socket socket = server.accept();

            try (BufferedReader in = new BufferedReader(
                new InputStreamReader(socket.getInputStream())
            )) {
                String input = in.readLine();

                if (input != null && !input.isEmpty()) {
                    try (FileWriter fw = new FileWriter("data.txt", true)) {
                        fw.write(input + "\n");
                    } catch (IOException e) {
                        System.out.println("Error writing to file: " + e.getMessage());
                    }

                    try {
                        ProcessBuilder pb = new ProcessBuilder("python", "--version");
                        pb.start();
                    } catch (IOException e) {
                        System.out.println("Error running python script: " + e.getMessage());
                    }

                    try {
                        ProcessBuilder pb = new ProcessBuilder("process", input);
                        pb.start();
                    } catch (IOException e) {
                        System.out.println("Error running process: " + e.getMessage());
                    }
                }
            }
        } catch (BindException e) {
            System.out.println("Error binding to port: " + e.getMessage());
        } catch (IOException e) {
            System.out.println("Error reading from socket: " + e.getMessage());
        }
    }
}