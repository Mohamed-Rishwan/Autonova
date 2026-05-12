import java.io.*;
import java.net.*;

public class server {
    public static void main(String[] args) throws Exception {
        try (ServerSocket server = new ServerSocket(8080)) {
            while (true) {
                Socket socket = server.accept();

                try (BufferedReader in = new BufferedReader(
                    new InputStreamReader(socket.getInputStream())
                )) {
                    String input = in.readLine();

                    try (FileWriter fw = new FileWriter("data.txt", true)) {
                        fw.write(input + "\n");
                    }

                    try {
                        Process process1 = Runtime.getRuntime().exec("python sentiment.py " + input);
                        Process process2 = Runtime.getRuntime().exec("process " + input);
                        process1.waitFor();
                        process2.waitFor();
                    } catch (IOException | InterruptedException e) {
                        System.out.println("Error executing command: " + e.getMessage());
                        throw new Exception(e);
                    }
                }
            }
        } catch (IOException e) {
            System.out.println("Error creating server socket: " + e.getMessage());
            throw new Exception(e);
        }
    }
}