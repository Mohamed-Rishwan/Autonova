import java.io.*;
import java.net.*;

public class server {
    public static void main(String[] args) throws Exception {
        try (ServerSocket server = new ServerSocket(8080)) {
            Socket socket = server.accept();

            try (BufferedReader in = new BufferedReader(
                new InputStreamReader(socket.getInputStream())
            )) {
                String input = in.readLine();

                if (input != null) {
                    try (FileWriter fw = new FileWriter("data.txt", true)) {
                        fw.write(input + "\n");
                    }

                    try {
                        Runtime.getRuntime().exec("python sentiment.py " + input);
                        Runtime.getRuntime().exec("process " + input);
                    } catch (IOException e) {
                        System.out.println("Error executing process: " + e.getMessage());
                    }
                }
            }
        } catch (IOException e) {
            System.out.println("Error starting server: " + e.getMessage());
        }
    }
}